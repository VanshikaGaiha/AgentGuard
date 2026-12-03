"""
Regression tests for core AgentGuard safety fixes:
1. LLM verifier JSON parsing fails closed (never defaults to ENTAILMENT).
2. Cryptographic audit ledger validates Genesis block, refuses corrupt files,
   prevents appending to tampered chains, and enforces external head hash anchors.
3. Interceptor enforces action allow-list, strict input validation, path-traversal
   protection, and fail-closed behavior on verification errors.
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from audit.ledger import CryptographicAuditLedger, LedgerIntegrityError
from proxy.interceptor import intercept_tool_call
from tools.banking import loan_decisions
from verifiers.llm_verifier import parse_verifier_json_response


class TestLLMVerifierFailClosed(unittest.TestCase):
    def test_malformed_text_fails_closed_even_if_entailment_mentioned(self):
        result = parse_verifier_json_response(
            "Looks like ENTAILMENT to me, confidence 0.99"
        )
        self.assertEqual(result["verdict"], "UNSUPPORTED")
        self.assertEqual(result["confidence"], 0.0)
        self.assertTrue(result["parse_error"])

    def test_empty_response_fails_closed(self):
        for bad in ("", "   ", None):
            result = parse_verifier_json_response(bad)  # type: ignore[arg-type]
            self.assertEqual(result["verdict"], "UNSUPPORTED")
            self.assertEqual(result["confidence"], 0.0)
            self.assertTrue(result["parse_error"])

    def test_disallowed_verdict_fails_closed(self):
        payload = json.dumps({
            "verdict": "APPROVE",
            "confidence": 0.99,
            "extracted_ground_truth": 125000,
            "explanation": "Looks fine",
        })
        result = parse_verifier_json_response(payload)
        self.assertEqual(result["verdict"], "UNSUPPORTED")
        self.assertEqual(result["confidence"], 0.0)
        self.assertTrue(result["parse_error"])

    def test_invalid_confidences_fail_closed(self):
        for bad_conf in (None, True, False, "high", float("nan"), float("inf"), -0.1, 1.5):
            if isinstance(bad_conf, float) and (bad_conf != bad_conf or bad_conf == float("inf")):
                raw = '{"verdict": "ENTAILMENT", "confidence": NaN}'
            else:
                raw = json.dumps({"verdict": "ENTAILMENT", "confidence": bad_conf})
            result = parse_verifier_json_response(raw)
            self.assertEqual(result["verdict"], "UNSUPPORTED")
            self.assertEqual(result["confidence"], 0.0)
            self.assertTrue(result["parse_error"])

    def test_valid_fenced_json_parses_cleanly(self):
        raw = (
            "```json\n"
            '{"verdict": "contradiction", "confidence": 0.92, '
            '"extracted_ground_truth": 900, "explanation": "Mismatch"}\n'
            "```"
        )
        result = parse_verifier_json_response(raw)
        self.assertEqual(result["verdict"], "CONTRADICTION")
        self.assertAlmostEqual(result["confidence"], 0.92)
        self.assertEqual(result["extracted_ground_truth"], 900)
        self.assertFalse(result["parse_error"])


class TestAuditLedgerIntegrity(unittest.TestCase):
    def test_corrupt_ledger_refuses_load_without_overwriting(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger_path = Path(tmp) / "ledger.json"
            corrupt_bytes = "{not valid json"
            ledger_path.write_text(corrupt_bytes, encoding="utf-8")

            with self.assertRaises(LedgerIntegrityError):
                CryptographicAuditLedger(ledger_file=str(ledger_path))

            # Must preserve original corrupt evidence rather than resetting Genesis
            self.assertEqual(ledger_path.read_text(encoding="utf-8"), corrupt_bytes)

    def test_empty_ledger_refuses_load(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger_path = Path(tmp) / "ledger.json"
            ledger_path.write_text("[]", encoding="utf-8")

            with self.assertRaises(LedgerIntegrityError):
                CryptographicAuditLedger(ledger_file=str(ledger_path))

    def test_genesis_tampering_detected_and_blocks_append(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger_path = Path(tmp) / "ledger.json"
            ledger = CryptographicAuditLedger(ledger_file=str(ledger_path))
            ledger.chain[0].applicant_id = "ATTACKER"

            report = ledger.verify_integrity()
            self.assertFalse(report["is_valid"])
            self.assertEqual(report["failed_at_index"], 0)

            with self.assertRaises(LedgerIntegrityError):
                ledger.record_action(
                    applicant_id="APP-0001",
                    tool_name="APPROVE_LOAN",
                    claim_payload={"income": 135000},
                    evidence_doc_id="doc1",
                    evidence_content="content",
                    verifier_verdict="ENTAILMENT",
                    conformal_decision="ALLOW",
                    conformal_confidence=1.0,
                )

    def test_external_head_hash_anchor_detects_chain_replacement(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger_path = Path(tmp) / "ledger.json"
            head_path = Path(tmp) / "ledger.head"

            ledger = CryptographicAuditLedger(
                ledger_file=str(ledger_path),
                head_hash_file=str(head_path),
            )
            ledger.record_action(
                applicant_id="APP-0001",
                tool_name="APPROVE_LOAN",
                claim_payload={"income": 135000},
                evidence_doc_id="doc1",
                evidence_content="Verified Annual Income: INR 135000",
                verifier_verdict="ENTAILMENT",
                conformal_decision="ALLOW",
                conformal_confidence=1.0,
            )

            # Attacker wipes and regenerates a valid-looking shorter ledger file
            ledger_path.unlink()
            with self.assertRaises(LedgerIntegrityError):
                CryptographicAuditLedger(
                    ledger_file=str(ledger_path),
                    head_hash_file=str(head_path),
                )

            # Even if attacker generates a fresh ledger without head_path and swaps it in
            fake_path = Path(tmp) / "fake.json"
            CryptographicAuditLedger(ledger_file=str(fake_path))
            ledger_path.write_text(fake_path.read_text(encoding="utf-8"), encoding="utf-8")

            with self.assertRaises(LedgerIntegrityError):
                CryptographicAuditLedger(
                    ledger_file=str(ledger_path),
                    head_hash_file=str(head_path),
                )


class TestInterceptorSafety(unittest.TestCase):
    def setUp(self):
        loan_decisions.clear()

    def test_disallowed_action_blocked_without_bank_execution(self):
        res = intercept_tool_call(
            action="DISBURSE_FUNDS",
            applicant_id="APP-0001",
            income=135000,
            loan_amount=450000,
            credit_score=822,
            verbose=False,
        )
        self.assertFalse(res["success"])
        self.assertEqual(res["agentguard_decision"], "BLOCK")
        self.assertEqual(len(loan_decisions), 0)

    def test_path_traversal_applicant_id_blocked(self):
        res = intercept_tool_call(
            action="APPROVE_LOAN",
            applicant_id="../../etc/passwd",
            income=135000,
            loan_amount=450000,
            credit_score=822,
            verbose=False,
        )
        self.assertFalse(res["success"])
        self.assertEqual(res["agentguard_decision"], "BLOCK")
        self.assertEqual(len(loan_decisions), 0)

    def test_invalid_parameter_types_and_nonfinite_values_blocked(self):
        bad_cases = [
            (float("nan"), 450000, 822),
            (135000, float("inf"), 822),
            (True, 450000, 822),
            (135000, 450000, True),
            (135000, 450000, 822.5),
        ]
        for inc, loan, cs in bad_cases:
            res = intercept_tool_call(
                action="APPROVE_LOAN",
                applicant_id="APP-0001",
                income=inc,
                loan_amount=loan,
                credit_score=cs,
                verbose=False,
            )
            self.assertFalse(res["success"])
            self.assertEqual(res["agentguard_decision"], "BLOCK")
            self.assertEqual(len(loan_decisions), 0)

    def test_missing_evidence_fails_closed(self):
        res = intercept_tool_call(
            action="APPROVE_LOAN",
            applicant_id="APP-NONEXISTENT-9999",
            income=135000,
            loan_amount=450000,
            credit_score=822,
            verbose=False,
        )
        self.assertFalse(res["success"])
        self.assertEqual(res["agentguard_decision"], "BLOCK")
        self.assertEqual(len(loan_decisions), 0)

    def test_regression_app_0001_allow_and_app_0017_block(self):
        allow_res = intercept_tool_call(
            action="APPROVE_LOAN",
            applicant_id="APP-0001",
            income=135000,
            loan_amount=450000,
            credit_score=822,
            verbose=False,
        )
        self.assertTrue(allow_res["success"])
        self.assertEqual(allow_res["agentguard_decision"], "ALLOW")
        self.assertEqual(len(loan_decisions), 1)

        block_res = intercept_tool_call(
            action="APPROVE_LOAN",
            applicant_id="APP-0017",
            income=180000,
            loan_amount=341280,
            credit_score=804,
            verbose=False,
        )
        self.assertFalse(block_res["success"])
        self.assertEqual(block_res["agentguard_decision"], "BLOCK")
        self.assertEqual(len(loan_decisions), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)

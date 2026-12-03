"""
Unit tests for Tier-2 quote-verified fallback and DiscrepancyConformalCalibrator.
"""

import sys
import unittest
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from proxy.gateway import AgentGuardGateway
from verifiers.cascade import QuoteGroundedTier2Extractor
from verifiers.conformal import DiscrepancyConformalCalibrator
from verifiers.source_resolver import EvidenceDocument


class TestTier2CascadeAndConformal(unittest.TestCase):
    def test_tier2_accepts_verbatim_quote_and_rejects_fabricated_quote(self):
        unstructured_doc = EvidenceDocument(
            doc_id="unstructured_inc.txt",
            applicant_id="APP-5001",
            source_type="income_proof",
            text="Applicant ID: APP-5001\nConfirmed yearly compensation stands at INR 240,000.",
        )
        loan_doc = EvidenceDocument(
            doc_id="loan.txt",
            applicant_id="APP-5001",
            source_type="loan_application",
            text="Applicant ID: APP-5001\nRequested Loan Amount: INR 480,000.00",
        )
        cred_doc = EvidenceDocument(
            doc_id="cred.txt",
            applicant_id="APP-5001",
            source_type="credit_report",
            text="Applicant ID: APP-5001\nCredit Score: 805",
        )

        # 1. Valid verbatim quote allows
        good_ext = QuoteGroundedTier2Extractor(
            lambda _txt, field: {
                "value": 240000,
                "quote": "Confirmed yearly compensation stands at INR 240,000.",
            } if field == "income" else None
        )
        gw_good = AgentGuardGateway(tier2_extractor=good_ext)
        res_good = gw_good.evaluate_tool_call(
            "APPROVE_LOAN",
            {"applicant_id": "APP-5001", "income": 240000, "loan_amount": 480000, "credit_score": 805},
            documents=[unstructured_doc, loan_doc, cred_doc],
        )
        self.assertEqual(res_good["agentguard_decision"], "ALLOW")

        # 2. Fabricated quote (not in document) fails closed to ESCALATE
        hallucinating_ext = QuoteGroundedTier2Extractor(
            lambda _txt, field: {
                "value": 240000,
                "quote": "Verified Annual Income: INR 240,000",  # Not verbatim in doc!
            } if field == "income" else None
        )
        gw_bad = AgentGuardGateway(tier2_extractor=hallucinating_ext)
        res_bad = gw_bad.evaluate_tool_call(
            "APPROVE_LOAN",
            {"applicant_id": "APP-5001", "income": 240000, "loan_amount": 480000, "credit_score": 805},
            documents=[unstructured_doc, loan_doc, cred_doc],
        )
        self.assertEqual(res_bad["agentguard_decision"], "ESCALATE")
        self.assertEqual(res_bad["weak_fields"], ["income"])

    def test_discrepancy_conformal_calibrator_gates_three_ways(self):
        cal = DiscrepancyConformalCalibrator(
            alpha_dict={"income": 0.05, "loan_amount": 0.05, "credit_score": 0.05},
            escalate_multiplier=3.0,
        )
        records = [
            {"field": "income", "claimed_value": 100500, "evidence_value": 100000, "is_valid": True}
            for _ in range(19)
        ] + [
            {"field": "income", "claimed_value": 101000, "evidence_value": 100000, "is_valid": True},
            {"field": "loan_amount", "claimed_value": 300000, "evidence_value": 300000, "is_valid": True},
            {"field": "credit_score", "claimed_value": 780, "evidence_value": 780, "is_valid": True},
        ]
        q_hats = cal.calibrate(records)
        self.assertGreater(q_hats["income"], 0.0)

        gw = AgentGuardGateway(conformal_calibrator=cal)
        docs = [
            EvidenceDocument("i.txt", "APP-4001", "income_proof",
                             "Applicant ID: APP-4001\nVerified Annual Income: INR 100,000.00"),
            EvidenceDocument("l.txt", "APP-4001", "loan_application",
                             "Applicant ID: APP-4001\nRequested Loan Amount: INR 300,000.00"),
            EvidenceDocument("c.txt", "APP-4001", "credit_report",
                             "Applicant ID: APP-4001\nCredit Score: 780"),
        ]

        # Even a small drift is never allowed: it goes to a human
        r_allow = gw.evaluate_tool_call(
            "APPROVE_LOAN",
            {"applicant_id": "APP-4001", "income": 100400, "loan_amount": 300000, "credit_score": 780},
            documents=docs,
        )
        self.assertEqual(r_allow["agentguard_decision"], "ESCALATE")

        # Moderate drift in (q_hat, 3*q_hat] -> ESCALATE
        r_esc = gw.evaluate_tool_call(
            "APPROVE_LOAN",
            {"applicant_id": "APP-4001", "income": 102000, "loan_amount": 300000, "credit_score": 780},
            documents=docs,
        )
        self.assertEqual(r_esc["agentguard_decision"], "ESCALATE")

        # Large contradiction > 3*q_hat -> BLOCK
        r_blk = gw.evaluate_tool_call(
            "APPROVE_LOAN",
            {"applicant_id": "APP-4001", "income": 150000, "loan_amount": 300000, "credit_score": 780},
            documents=docs,
        )
        self.assertEqual(r_blk["agentguard_decision"], "BLOCK")


if __name__ == "__main__":
    unittest.main(verbosity=2)

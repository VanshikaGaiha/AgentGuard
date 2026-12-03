"""Regression tests for extraction, calibration, receipt, audit and single-gate fixes."""

import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("AGENTGUARD_AUDIT_DB", str(Path(tempfile.mkdtemp()) / "audit.db"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd

from proxy.gateway import AgentGuardGateway
from proxy.interceptor import intercept_tool_call
from proxy.mcp_server import AgentGuardMCPServer
from proxy.receipts import ReceiptError
from tools.banking import approve_loan, loan_decisions
from verifiers.conformal import DiscrepancyConformalCalibrator
from verifiers.source_resolver import Ambiguous, EvidenceDocument, extract_field_with_quote

BASE = Path(__file__).resolve().parent.parent


def docs(income="Annual Income: INR 100000", date="2026-06-01"):
    return [
        EvidenceDocument("i", "A1", "income_proof", income, issued_at=date),
        EvidenceDocument("l", "A1", "loan_application", "Loan Amount: INR 200000"),
        EvidenceDocument("c", "A1", "credit_report", "Credit Score: 700"),
    ]


CLAIMS = {"applicant_id": "A1", "income": 100000, "loan_amount": 200000, "credit_score": 700}


class TestExtraction(unittest.TestCase):
    def value(self, text, field):
        return extract_field_with_quote(text, field)[0]

    def test_previous_and_spouse_values_ignored(self):
        self.assertEqual(self.value("Previous Credit Score: 810\nCredit Score: 540", "credit_score"), 540)
        self.assertEqual(self.value("Spouse Annual Income: INR 900000\nAnnual Income: INR 100000", "income"), 100000)
        self.assertIsNone(extract_field_with_quote("Spouse Annual Income: INR 900000", "income"))

    def test_units(self):
        self.assertEqual(self.value("Annual Income: INR 1.2 crore", "income"), 12_000_000)
        self.assertEqual(self.value("Monthly Income: INR 1.5 lakh", "income"), 1_800_000)

    def test_unreadable_or_differing_values_are_ambiguous(self):
        for text, field in [
            ("Credit Score: 7800", "credit_score"),
            ("Annual Income: INR 12k", "income"),
            ("Annual Income: INR 100000 (estimated)", "income"),
            ("Credit Score: 700\nCredit Score: 800", "credit_score"),
        ]:
            self.assertIsInstance(extract_field_with_quote(text, field), Ambiguous, text)

    def test_newer_unreadable_source_escalates(self):
        d = docs() + [EvidenceDocument("i2", "A1", "income_proof", "Annual Income: about 5", issued_at="2026-07-01")]
        res = AgentGuardGateway().evaluate_tool_call("APPROVE_LOAN", CLAIMS, d)
        self.assertEqual((res["agentguard_decision"], res["weak_fields"]), ("ESCALATE", ["income"]))


class TestNeverAllowMismatch(unittest.TestCase):
    def test_calibrator_cannot_allow_false_claim(self):
        cal = DiscrepancyConformalCalibrator()
        cal.calibrate([{"field": "loan_amount", "claimed_value": 110000, "evidence_value": 100000}] * 40)
        res = AgentGuardGateway(conformal_calibrator=cal).evaluate_tool_call(
            "APPROVE_LOAN", {**CLAIMS, "loan_amount": 218000}, docs())
        self.assertEqual(res["agentguard_decision"], "ESCALATE")
        self.assertNotIn("receipt", res)


class TestDefaults(unittest.TestCase):
    def test_direct_bank_call_needs_receipt(self):
        before = len(loan_decisions)
        with self.assertRaises(ReceiptError):
            approve_loan("APP-9999", 1, 999999999, 300)
        self.assertEqual(len(loan_decisions), before)

    def test_mcp_has_audit_ledger(self):
        self.assertIsNotNone(AgentGuardMCPServer().gateway.ledger)

    def test_interceptor_applies_rule_card(self):
        a = pd.read_csv(BASE / "data/processed/applicant_sample_400.csv")
        r = a[a.credit_score < 650].iloc[0]
        res = intercept_tool_call("APPROVE_LOAN", r.applicant_id, float(r.income),
                                  float(r.loan_amount), int(r.credit_score), verbose=False)
        self.assertEqual(res["agentguard_decision"], "BLOCK")
        self.assertIn("minimum_credit_score", res["weak_fields"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

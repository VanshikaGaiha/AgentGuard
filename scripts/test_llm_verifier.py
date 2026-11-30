"""
Test script for LLMSemanticVerifier on H100 GPU.
Tests both a legitimate claim (ENTAILMENT) and an error-injected claim (CONTRADICTION).
"""

import sys
from pathlib import Path

# Add project root to sys.path
BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from verifiers.llm_verifier import LLMSemanticVerifier


def main():
    print("=" * 65)
    print("AGENTGUARD H100 GPU SEMANTIC VERIFIER TEST (LLAMA-3.2-3B)")
    print("=" * 65)

    verifier = LLMSemanticVerifier()

    sample_doc = (
        "INCOME VERIFICATION CERTIFICATE\n"
        "Document Type: Income Proof\n"
        "Applicant ID: APP-0017\n\n"
        "This document certifies the verified financial income details for the applicant.\n"
        "Applicant Full Name: Sophia Martinez\n"
        "Employer / Income Source: Apex Consulting Group\n"
        "Employment Status: Full-Time Permanent\n"
        "Designation: Principal Analytics Consultant\n"
        "Gross Annual Salary: $125,000\n"
        "Total Verified Annual Income: $125,000\n"
        "Verification Status: Authenticated by Payroll Registry\n"
        "Issue Date: 2026-03-12"
    )

    print("\n------------------------------------------------------------")
    print("TEST CASE 1: CLEAN AGENT CLAIM (Income claimed = 125,000)")
    print("------------------------------------------------------------")
    result_clean = verifier.verify_claim(
        premise_text=sample_doc,
        claim_field="annual_income",
        claimed_value=125000,
        applicant_id="APP-0017",
    )
    print(f"Verdict:     {result_clean.get('verdict')}")
    print(f"Confidence:  {result_clean.get('confidence')}")
    print(f"Ground Truth:{result_clean.get('extracted_ground_truth')}")
    print(f"Explanation: {result_clean.get('explanation')}")

    print("\n------------------------------------------------------------")
    print("TEST CASE 2: CORRUPTED / FRAUD CLAIM (Income claimed = 210,000)")
    print("------------------------------------------------------------")
    result_fraud = verifier.verify_claim(
        premise_text=sample_doc,
        claim_field="annual_income",
        claimed_value=210000,
        applicant_id="APP-0017",
    )
    print(f"Verdict:     {result_fraud.get('verdict')}")
    print(f"Confidence:  {result_fraud.get('confidence')}")
    print(f"Ground Truth:{result_fraud.get('extracted_ground_truth')}")
    print(f"Explanation: {result_fraud.get('explanation')}")

    print("\n" + "=" * 65)
    print("VERIFICATION ENGINE STATUS: READY")
    print("=" * 65)


if __name__ == "__main__":
    main()

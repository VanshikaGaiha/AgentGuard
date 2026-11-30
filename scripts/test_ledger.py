"""
Test script for Cryptographic Audit Ledger.
Demonstrates tamper-evident hash chaining and tampering detection.
"""

import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from audit.ledger import CryptographicAuditLedger


def main():
    print("=" * 65)
    print("AGENTGUARD CRYPTOGRAPHIC AUDIT LEDGER DEMONSTRATION")
    print("=" * 65)

    ledger_path = BASE_DIR / "data" / "processed" / "audit_ledger.json"
    if ledger_path.exists():
        ledger_path.unlink()  # Start fresh for test

    ledger = CryptographicAuditLedger(ledger_file=str(ledger_path))
    print(f"Initialized Ledger with Genesis Block. Current chain length: {len(ledger.chain)}")

    # 1. Record an approved claim action
    print("\n[Action 1] Recording APPROVE action for APP-0017...")
    b1 = ledger.record_action(
        applicant_id="APP-0017",
        tool_name="approve_loan",
        claim_payload={"annual_income": 125000, "requested_loan": 35000, "credit_score": 780},
        evidence_doc_id="APP-0017_income_proof.txt",
        evidence_content="Verified annual salary: $125,000",
        verifier_verdict="ENTAILMENT",
        conformal_decision="APPROVE",
        conformal_confidence=0.99,
    )
    print(f"  Block #{b1.index} recorded | Hash: {b1.hash[:16]}... | PrevHash: {b1.prev_hash[:16]}...")

    # 2. Record a rejected fraud claim
    print("\n[Action 2] Recording REJECT action for APP-0042 (Fraud Attempt)...")
    b2 = ledger.record_action(
        applicant_id="APP-0042",
        tool_name="approve_loan",
        claim_payload={"annual_income": 250000, "requested_loan": 90000, "credit_score": 520},
        evidence_doc_id="APP-0042_income_proof.txt",
        evidence_content="Verified annual salary: $45,000",
        verifier_verdict="CONTRADICTION",
        conformal_decision="REJECT",
        conformal_confidence=0.0,
    )
    print(f"  Block #{b2.index} recorded | Hash: {b2.hash[:16]}... | PrevHash: {b2.prev_hash[:16]}...")

    # 3. Verify integrity
    print("\n------------------------------------------------------------")
    print("VERIFYING LEDGER CRYPTOGRAPHIC INTEGRITY:")
    print("------------------------------------------------------------")
    audit_report = ledger.verify_integrity()
    print(f"  Chain Valid:        {audit_report['is_valid']}")
    print(f"  Total Blocks:       {audit_report['total_blocks']}")
    print(f"  Audit Status:       {audit_report['message']}")

    # 4. Demonstrate Tamper Detection Attack
    print("\n------------------------------------------------------------")
    print("ADVERSARIAL SIMULATION: MALICIOUS LEDGER TAMPERING")
    print("------------------------------------------------------------")
    print("Attacker attempts to alter Block #1 claim payload post-facto...")
    ledger.chain[1].claim_payload["annual_income"] = 999999  # Malicious mutation

    tamper_report = ledger.verify_integrity()
    print(f"  Chain Valid:        {tamper_report['is_valid']}")
    print(f"  Failed At Block:    {tamper_report.get('failed_at_index')}")
    print(f"  Security Alert:     {tamper_report.get('error')}")

    print("\n" + "=" * 65)
    print("CRYPTOGRAPHIC AUDIT LEDGER: FULLY OPERATIONAL")
    print("=" * 65)


if __name__ == "__main__":
    main()

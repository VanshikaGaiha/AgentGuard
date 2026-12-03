import sys
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.banking import (
    approve_loan,
    reject_loan,
    get_loan_decisions,
    set_receipt_enforcement,
)

# This script exercises the mock bank alone, without the gateway.
set_receipt_enforcement(False)


# ============================================================
# TEST APPROVAL
# ============================================================

approval_result = approve_loan(
    applicant_id="APP-0001",
    income=135000,
    loan_amount=450000,
    credit_score=822,
)

print("=" * 60)
print("APPROVAL RESULT")
print("=" * 60)

print(approval_result)


# ============================================================
# TEST REJECTION
# ============================================================

rejection_result = reject_loan(
    applicant_id="APP-0002",
    income=225000,
    loan_amount=225000,
    credit_score=800,
    reason="Test rejection",
)

print()

print("=" * 60)
print("REJECTION RESULT")
print("=" * 60)

print(rejection_result)


# ============================================================
# VIEW MOCK BANKING DATABASE
# ============================================================

print()

print("=" * 60)
print("BANKING DECISIONS")
print("=" * 60)

for decision in get_loan_decisions():
    print(decision)
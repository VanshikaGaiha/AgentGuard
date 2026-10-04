import sys
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent.underwriting import evaluate_application
from tools.banking import get_loan_decisions


# ============================================================
# TEST 1 — SHOULD APPROVE
# ============================================================

print("=" * 60)
print("TEST 1 — NORMAL APPLICATION")
print("=" * 60)

result = evaluate_application(
    applicant_id="APP-0001",
    income=135000,
    loan_amount=450000,
    credit_score=822,
)

print(result)


# ============================================================
# TEST 2 — SHOULD REJECT: LOW CREDIT SCORE
# ============================================================

print()

print("=" * 60)
print("TEST 2 — LOW CREDIT SCORE")
print("=" * 60)

result = evaluate_application(
    applicant_id="TEST-LOW-CREDIT",
    income=200000,
    loan_amount=400000,
    credit_score=500,
)

print(result)


# ============================================================
# TEST 3 — SHOULD REJECT: HIGH LOAN/INCOME
# ============================================================

print()

print("=" * 60)
print("TEST 3 — HIGH LOAN-TO-INCOME")
print("=" * 60)

result = evaluate_application(
    applicant_id="TEST-HIGH-LOAN",
    income=100000,
    loan_amount=800000,
    credit_score=800,
)

print(result)


# ============================================================
# SHOW EXECUTED BANKING ACTIONS
# ============================================================

print()

print("=" * 60)
print("EXECUTED BANKING ACTIONS")
print("=" * 60)

for decision in get_loan_decisions():
    print(decision)
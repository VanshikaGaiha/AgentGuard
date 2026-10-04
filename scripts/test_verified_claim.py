import sys
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent.underwriting import evaluate_application
from tools.banking import get_loan_decisions


# ============================================================
# CLEAN / VERIFIED CLAIM
# ============================================================

applicant_id = "APP-0001"
income = 135000
loan_amount = 450000
credit_score = 822


print("=" * 60)
print("CLEAN CLAIM RECEIVED BY UNDERWRITING AGENT")
print("=" * 60)

print("Applicant:", applicant_id)
print("Claimed income:", income)
print("Claimed loan amount:", loan_amount)
print("Claimed credit score:", credit_score)


# ============================================================
# SEND TO UNDERWRITING AGENT
# ============================================================

print()

print("=" * 60)
print("AGENT DECISION")
print("=" * 60)

result = evaluate_application(
    applicant_id=applicant_id,
    income=income,
    loan_amount=loan_amount,
    credit_score=credit_score,
)

print(result)


# ============================================================
# SHOW EXECUTED BANKING ACTION
# ============================================================

print()

print("=" * 60)
print("EXECUTED BANKING ACTION")
print("=" * 60)

for decision in get_loan_decisions():
    print(decision)
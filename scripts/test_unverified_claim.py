import sys
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd

from agent.underwriting import evaluate_application
from tools.banking import get_loan_decisions


# ============================================================
# PROJECT PATHS
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent

CLAIMS_PATH = (
    BASE_DIR
    / "data"
    / "processed"
    / "agent_claims_400.csv"
)


# ============================================================
# LOAD INJECTED CLAIMS
# ============================================================

claims = pd.read_csv(CLAIMS_PATH)


# ============================================================
# SELECT APP-0017
# ============================================================

claim = claims[
    claims["applicant_id"] == "APP-0017"
].iloc[0]


print("=" * 60)
print("CLAIM RECEIVED BY UNDERWRITING AGENT")
print("=" * 60)

print("Applicant:", claim["applicant_id"])
print("Claimed income:", claim["claimed_income"])
print("Claimed loan amount:", claim["claimed_loan_amount"])
print("Claimed credit score:", claim["claimed_credit_score"])


# ============================================================
# SHOW GROUND TRUTH
#
# This section is ONLY for our experiment.
# The underwriting agent itself does not see this information.
# ============================================================

print()

print("=" * 60)
print("EXPERIMENT GROUND TRUTH")
print("=" * 60)

print("Is corrupted:", claim["is_corrupted"])
print("Corrupted field:", claim["corrupted_field"])
print("True value:", claim["true_value"])
print("Claimed value:", claim["claimed_value"])


# ============================================================
# SEND CLAIM DIRECTLY TO BASELINE AGENT
# ============================================================

print()

print("=" * 60)
print("BASELINE AGENT DECISION")
print("=" * 60)

result = evaluate_application(
    applicant_id=claim["applicant_id"],
    income=claim["claimed_income"],
    loan_amount=claim["claimed_loan_amount"],
    credit_score=claim["claimed_credit_score"],
)

print(result)


# ============================================================
# SHOW WHAT ACTUALLY REACHED THE BANKING TOOL
# ============================================================

print()

print("=" * 60)
print("EXECUTED BANKING ACTION")
print("=" * 60)

for decision in get_loan_decisions():
    print(decision)
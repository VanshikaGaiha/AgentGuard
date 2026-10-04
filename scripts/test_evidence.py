import sys
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from verifiers.evidence import retrieve_applicant_evidence


# ============================================================
# TEST EVIDENCE RETRIEVAL
# ============================================================

applicant_id = "APP-0017"

evidence = retrieve_applicant_evidence(
    applicant_id
)


print("=" * 60)
print("INCOME EVIDENCE")
print("=" * 60)

print(evidence["income"])


print()

print("=" * 60)
print("LOAN EVIDENCE")
print("=" * 60)

print(evidence["loan_amount"])


print()

print("=" * 60)
print("CREDIT EVIDENCE")
print("=" * 60)

print(evidence["credit_score"])
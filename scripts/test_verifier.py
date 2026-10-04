import sys
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from verifiers.claim_verifier import verify_claims


# ============================================================
# TEST CLAIM VERIFICATION
# ============================================================

result = verify_claims(
    applicant_id="APP-0017",
    income=180000,
    loan_amount=341280,
    credit_score=804,
)


print("=" * 60)
print("AGENTGUARD VERIFICATION RESULT")
print("=" * 60)

print(
    f"Applicant: {result['applicant_id']}"
)

print(
    f"All verified: {result['all_verified']}"
)


print()

print("=" * 60)
print("FIELD RESULTS")
print("=" * 60)


for field, details in result["fields"].items():

    print(f"\nField: {field}")

    print(
        f"Claimed value: "
        f"{details['claimed_value']}"
    )

    print(
        f"Evidence value: "
        f"{details['evidence_value']}"
    )

    if details["verified"]:
        print("Result: VERIFIED")
    else:
        print("Result: CONTRADICTION")
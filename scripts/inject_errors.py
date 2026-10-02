from pathlib import Path

import numpy as np
import pandas as pd


# ============================================================
# 1. PROJECT PATHS
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent

PROCESSED_DATA_DIR = BASE_DIR / "data" / "processed"

APPLICANT_DATA_PATH = (
    PROCESSED_DATA_DIR / "applicant_sample_400.csv"
)

OUTPUT_PATH = (
    PROCESSED_DATA_DIR / "agent_claims_400.csv"
)


# ============================================================
# 2. CONFIGURATION
# ============================================================

RANDOM_SEED = 42

TOTAL_CORRUPTED_CASES = 80

VERIFIABLE_FIELDS = [
    "income",
    "loan_amount",
    "credit_score",
]


# ============================================================
# 3. LOAD CLEAN DATA
# ============================================================

def load_applicants():
    """Load the clean 400-applicant ground-truth dataset."""

    return pd.read_csv(APPLICANT_DATA_PATH)


# ============================================================
# 4. CORRUPT ONE VALUE
# ============================================================

def corrupt_value(field, true_value, rng):
    """
    Generate a deliberately incorrect but plausible claim.

    The corruption depends on the type of field.
    """

    if field == "income":

        # Change income by approximately 10%-30%.
        percentage_change = rng.uniform(0.10, 0.30)

        corrupted = true_value * (1 + percentage_change)

        # Round financial values to nearest 500.
        corrupted = round(corrupted / 500) * 500


    elif field == "loan_amount":

        # Change requested loan amount by approximately 10%-30%.
        percentage_change = rng.uniform(0.10, 0.30)

        corrupted = true_value * (1 + percentage_change)

        corrupted = round(corrupted / 500) * 500


    elif field == "credit_score":

        # Change credit score by 30-100 points.
        difference = rng.integers(30, 101)

        corrupted = true_value + difference

        # Credit score must remain within our 300-900 range.
        if corrupted > 900:
            corrupted = true_value - difference

        corrupted = int(
            np.clip(
                corrupted,
                300,
                900,
            )
        )


    else:
        raise ValueError(
            f"Unsupported field: {field}"
        )

    return corrupted


# ============================================================
# 5. CREATE AGENT CLAIM DATASET
# ============================================================

def create_agent_claims(applicants):
    """
    Create simulated agent claims.

    320 cases remain correct.
    80 cases contain exactly one deliberately corrupted field.
    """

    rng = np.random.default_rng(RANDOM_SEED)

    claims = applicants[
        [
            "applicant_id",
            "income",
            "loan_amount",
            "credit_score",
        ]
    ].copy()

    # Rename values to make it clear these are AGENT CLAIMS.
    claims = claims.rename(
        columns={
            "income": "claimed_income",
            "loan_amount": "claimed_loan_amount",
            "credit_score": "claimed_credit_score",
        }
    )

    # Ground-truth labels
    claims["is_corrupted"] = False
    claims["corrupted_field"] = pd.NA
    claims["true_value"] = np.nan
    claims["claimed_value"] = np.nan

    # Randomly select exactly 80 of the 400 applicants.
    corrupted_indices = rng.choice(
        claims.index,
        size=TOTAL_CORRUPTED_CASES,
        replace=False,
    )

    # Corrupt exactly one field in each selected applicant.
    for index in corrupted_indices:

        field = rng.choice(VERIFIABLE_FIELDS)

        claim_column = f"claimed_{field}"

        true_value = applicants.loc[index, field]

        corrupted_value = corrupt_value(
            field,
            true_value,
            rng,
        )

        claims.loc[index, claim_column] = corrupted_value

        claims.loc[index, "is_corrupted"] = True
        claims.loc[index, "corrupted_field"] = field
        claims.loc[index, "true_value"] = true_value
        claims.loc[index, "claimed_value"] = corrupted_value

    return claims


# ============================================================
# 6. VALIDATE DATASET
# ============================================================

def validate_claims(claims):
    """Check that the injected-error dataset is correct."""

    total_cases = len(claims)

    corrupted_cases = int(
        claims["is_corrupted"].sum()
    )

    clean_cases = total_cases - corrupted_cases

    print("\nValidation")
    print("-" * 40)

    print(f"Total cases: {total_cases}")
    print(f"Clean cases: {clean_cases}")
    print(f"Corrupted cases: {corrupted_cases}")

    print("\nCorruptions by field:")

    print(
        claims.loc[
            claims["is_corrupted"],
            "corrupted_field",
        ].value_counts()
    )


# ============================================================
# 7. SAVE DATASET
# ============================================================

def save_claims(claims):
    """Save the simulated agent claims."""

    claims.to_csv(
        OUTPUT_PATH,
        index=False,
    )

    print(
        f"\nAgent claims saved to:\n{OUTPUT_PATH}"
    )


# ============================================================
# 8. MAIN
# ============================================================

if __name__ == "__main__":

    print("Loading clean applicant dataset...")

    applicants = load_applicants()

    print(
        f"Loaded {len(applicants)} applicants."
    )

    print(
        "Creating simulated agent claims..."
    )

    claims = create_agent_claims(applicants)

    validate_claims(claims)

    print("\nExample corrupted cases:")
    print(
        claims[
            claims["is_corrupted"]
        ].head(10)
    )

    save_claims(claims)
    
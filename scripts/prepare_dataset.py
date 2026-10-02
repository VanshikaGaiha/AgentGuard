from pathlib import Path

import numpy as np
import pandas as pd


# ============================================================
# 1. PROJECT PATHS
# ============================================================

# Root folder: Agent Guard/
BASE_DIR = Path(__file__).resolve().parent.parent

# Data folders
RAW_DATA_DIR = BASE_DIR / "data" / "raw"
PROCESSED_DATA_DIR = BASE_DIR / "data" / "processed"

# Raw dataset files
APPLICATION_PATH = RAW_DATA_DIR / "application_train.csv"
BUREAU_PATH = RAW_DATA_DIR / "bureau.csv"


# ============================================================
# 2. LOAD RAW DATA
# ============================================================

def load_data():
    """Load the raw Home Credit datasets."""

    # We only need these three application-level fields.
    application = pd.read_csv(
        APPLICATION_PATH,
        usecols=[
            "SK_ID_CURR",
            "AMT_INCOME_TOTAL",
            "AMT_CREDIT",
        ],
    )

    # Load bureau history.
    bureau = pd.read_csv(BUREAU_PATH)

    return application, bureau


# ============================================================
# 3. CREATE ACCOUNT-LEVEL BUREAU FEATURES
# ============================================================

def prepare_bureau_features(bureau):
    """
    Create account-level features used later for
    applicant-level credit scoring.
    """

    # Work on a copy instead of modifying the original dataframe.
    bureau = bureau.copy()

    # --------------------------------------------------------
    # Active credit account
    # --------------------------------------------------------
    # Active -> 1
    # Everything else -> 0
    bureau["is_active"] = (
        bureau["CREDIT_ACTIVE"] == "Active"
    ).astype(int)

    # --------------------------------------------------------
    # Bad debt account
    # --------------------------------------------------------
    # Bad debt -> 1
    # Everything else -> 0
    bureau["is_bad_debt"] = (
        bureau["CREDIT_ACTIVE"] == "Bad debt"
    ).astype(int)

    # --------------------------------------------------------
    # Credit utilization
    # --------------------------------------------------------
    # utilization =
    # current debt / total credit originally extended
    bureau["utilization"] = (
        bureau["AMT_CREDIT_SUM_DEBT"]
        / bureau["AMT_CREDIT_SUM"]
    )

    # Division by zero can create +infinity or -infinity.
    # Convert those values into NaN.
    bureau["utilization"] = bureau["utilization"].replace(
        [np.inf, -np.inf],
        np.nan,
    )

    # Keep utilization between 0 and 1.
    bureau["utilization"] = bureau["utilization"].clip(
        lower=0,
        upper=1,
    )

    return bureau


# ============================================================
# 4. AGGREGATE BUREAU ACCOUNTS BY APPLICANT
# ============================================================

def aggregate_bureau(bureau):
    """
    Convert multiple bureau account rows into
    one row per applicant.
    """

    bureau_agg = (
        bureau.groupby("SK_ID_CURR")
        .agg(
            # Number of currently active credit accounts
            num_active_loans=("is_active", "sum"),

            # Number of accounts marked as bad debt
            num_bad_debt=("is_bad_debt", "sum"),

            # Worst overdue duration
            max_days_overdue=("CREDIT_DAY_OVERDUE", "max"),

            # Total amount currently overdue
            total_overdue_amount=("AMT_CREDIT_SUM_OVERDUE", "sum"),

            # Average credit utilization
            avg_utilization=("utilization", "mean"),
        )
        .reset_index()
    )

    return bureau_agg


# ============================================================
# 5. CALCULATE EXPLAINABLE CREDIT SCORE
# ============================================================

def calculate_credit_score(bureau_agg):
    """
    Calculate the project's explainable credit score.

    Score starts at 900 and penalties are applied for:
    - overdue days
    - bad debt
    - overdue amount
    - credit utilization
    """

    bureau_agg = bureau_agg.copy()

    bureau_agg["credit_score"] = (
        900
        - (bureau_agg["max_days_overdue"] * 2)
        - (bureau_agg["num_bad_debt"] * 100)
        - (bureau_agg["total_overdue_amount"] / 1000)
        - (bureau_agg["avg_utilization"] * 300)
    )

    # Keep score within the project's 300-900 range.
    bureau_agg["credit_score"] = (
        bureau_agg["credit_score"]
        .clip(lower=300, upper=900)
        .round()
        .astype("Int64")
    )

    return bureau_agg
def merge_datasets(application, bureau_agg):
    """Merge application data with aggregated bureau data."""

    merged = application.merge(
        bureau_agg,
        on="SK_ID_CURR",
        how="inner",
    )

    return merged

def create_final_sample(merged):
    """Clean the merged data and create the reproducible 400-applicant sample."""

    final = merged.copy()

    # Rename application columns to project-friendly names
    final = final.rename(
        columns={
            "AMT_INCOME_TOTAL": "income",
            "AMT_CREDIT": "loan_amount",
        }
    )

    # Remove applicants without the evidence needed by AgentGuard
    final = final.dropna(
        subset=[
            "income",
            "loan_amount",
            "credit_score",
        ]
    )

    # Select exactly the fields needed by the project
    final = final[
        [
            "SK_ID_CURR",
            "income",
            "loan_amount",
            "credit_score",
            "num_active_loans",
            "avg_utilization",
            "max_days_overdue",
            "total_overdue_amount",
        ]
    ]

    # Reproducible random sample
    final = final.sample(
        n=400,
        random_state=42,
    ).reset_index(drop=True)

    # Create project-specific anonymous applicant IDs
    final.insert(
        0,
        "applicant_id",
        [f"APP-{i:04d}" for i in range(1, len(final) + 1)],
    )

    # Original Home Credit ID is no longer needed
    final = final.drop(columns=["SK_ID_CURR"])

    return final
    
# ============================================================
# 6. RUN THE CURRENT DATA-PREPARATION PIPELINE
# ============================================================

if __name__ == "__main__":

    # Step 1: Load raw CSV files
    application, bureau = load_data()

    # Step 2: Create account-level bureau features
    bureau = prepare_bureau_features(bureau)

    # Step 3: Aggregate multiple accounts into one row/applicant
    bureau_agg = aggregate_bureau(bureau)

    # Step 4: Calculate credit score
    bureau_agg = calculate_credit_score(bureau_agg)

    # --------------------------------------------------------
    # TEMPORARY OUTPUT FOR VERIFICATION
    # --------------------------------------------------------

    print(
        bureau_agg[
            [
                "SK_ID_CURR",
                "max_days_overdue",
                "num_bad_debt",
                "total_overdue_amount",
                "avg_utilization",
                "credit_score",
            ]
        ].head(20)
    )

    print("\nCredit score statistics:")
    print(bureau_agg["credit_score"].describe())
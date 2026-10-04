import sys
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd

from verifiers.claim_verifier import verify_claims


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

RESULTS_PATH = (
    BASE_DIR
    / "data"
    / "processed"
    / "baseline_evaluation_results.csv"
)


# ============================================================
# LOAD CLAIM DATASET
# ============================================================

def load_claims():
    """Load the controlled 400-case claim dataset."""

    return pd.read_csv(CLAIMS_PATH)


# ============================================================
# RUN AGENTGUARD VERIFICATION
# ============================================================

def evaluate_claims(claims):
    """Run deterministic AgentGuard V1 over every claim."""

    results = []

    for _, row in claims.iterrows():

        verification = verify_claims(
            applicant_id=row["applicant_id"],
            income=row["claimed_income"],
            loan_amount=row["claimed_loan_amount"],
            credit_score=row["claimed_credit_score"],
        )

        predicted_corrupted = not verification["all_verified"]

        results.append(
            {
                "applicant_id": row["applicant_id"],
                "actual_corrupted": bool(
                    row["is_corrupted"]
                ),
                "predicted_corrupted": predicted_corrupted,
                "actual_corrupted_field": (
                    row["corrupted_field"]
                    if pd.notna(row["corrupted_field"])
                    else None
                ),
            }
        )

    return pd.DataFrame(results)


# ============================================================
# CONFUSION MATRIX
# ============================================================

def calculate_metrics(results):
    """Calculate binary corruption-detection metrics."""

    tp = (
        (results["actual_corrupted"] == True)
        & (results["predicted_corrupted"] == True)
    ).sum()

    tn = (
        (results["actual_corrupted"] == False)
        & (results["predicted_corrupted"] == False)
    ).sum()

    fp = (
        (results["actual_corrupted"] == False)
        & (results["predicted_corrupted"] == True)
    ).sum()

    fn = (
        (results["actual_corrupted"] == True)
        & (results["predicted_corrupted"] == False)
    ).sum()

    precision = (
        tp / (tp + fp)
        if (tp + fp) > 0
        else 0
    )

    recall = (
        tp / (tp + fn)
        if (tp + fn) > 0
        else 0
    )

    f1 = (
        2 * precision * recall / (precision + recall)
        if (precision + recall) > 0
        else 0
    )

    accuracy = (
        (tp + tn)
        / len(results)
    )

    false_positive_rate = (
        fp / (fp + tn)
        if (fp + tn) > 0
        else 0
    )

    return {
        "TP": int(tp),
        "TN": int(tn),
        "FP": int(fp),
        "FN": int(fn),
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "accuracy": accuracy,
        "false_positive_rate": false_positive_rate,
    }


# ============================================================
# DISPLAY RESULTS
# ============================================================

def print_metrics(metrics):

    print("\n" + "=" * 60)
    print("AGENTGUARD V1 — BASELINE EVALUATION")
    print("=" * 60)

    print("\nConfusion Matrix")
    print("-" * 40)

    print(f"True Positives:  {metrics['TP']}")
    print(f"True Negatives:  {metrics['TN']}")
    print(f"False Positives: {metrics['FP']}")
    print(f"False Negatives: {metrics['FN']}")

    print("\nMetrics")
    print("-" * 40)

    print(
        f"Precision:           "
        f"{metrics['precision']:.4f}"
    )

    print(
        f"Recall:              "
        f"{metrics['recall']:.4f}"
    )

    print(
        f"F1 Score:            "
        f"{metrics['f1']:.4f}"
    )

    print(
        f"Accuracy:            "
        f"{metrics['accuracy']:.4f}"
    )

    print(
        f"False Positive Rate: "
        f"{metrics['false_positive_rate']:.4f}"
    )


# ============================================================
# MAIN
# ============================================================

if __name__ == "__main__":

    print("Loading controlled claim dataset...")

    claims = load_claims()

    print(
        f"Loaded {len(claims)} cases."
    )

    print(
        "Running AgentGuard V1 verification..."
    )

    results = evaluate_claims(claims)

    metrics = calculate_metrics(results)

    print_metrics(metrics)

    results.to_csv(
        RESULTS_PATH,
        index=False,
    )

    print(
        f"\nDetailed results saved to:\n"
        f"{RESULTS_PATH}"
    )
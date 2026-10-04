import sys
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd

from verifiers.retrieval.bm25 import BM25Retriever


# ============================================================
# PROJECT PATHS
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent

APPLICANT_PATH = (
    BASE_DIR
    / "data"
    / "processed"
    / "applicant_sample_400.csv"
)

RESULTS_PATH = (
    BASE_DIR
    / "data"
    / "processed"
    / "bm25_evaluation_results.csv"
)


# ============================================================
# QUERY DEFINITIONS
# ============================================================

QUERY_TYPES = {
    "income": {
        "query_template": (
            "verified annual income for applicant {applicant_id}"
        ),
        "filename_template": (
            "{applicant_id}_income_proof.txt"
        ),
    },

    "loan_amount": {
        "query_template": (
            "requested loan amount for applicant {applicant_id}"
        ),
        "filename_template": (
            "{applicant_id}_loan_application.txt"
        ),
    },

    "credit_score": {
        "query_template": (
            "credit score for applicant {applicant_id}"
        ),
        "filename_template": (
            "{applicant_id}_credit_report.txt"
        ),
    },
}


# ============================================================
# LOAD APPLICANTS
# ============================================================

def load_applicants():
    """Load applicant IDs used for retrieval evaluation."""

    return pd.read_csv(
        APPLICANT_PATH,
        usecols=["applicant_id"],
    )


# ============================================================
# EVALUATE BM25
# ============================================================

def evaluate_bm25(
    retriever,
    applicants,
):
    """
    Evaluate BM25 retrieval across every applicant
    and every evidence type.
    """

    evaluation_results = []

    for _, row in applicants.iterrows():

        applicant_id = row["applicant_id"]

        for evidence_type, config in QUERY_TYPES.items():

            query = config[
                "query_template"
            ].format(
                applicant_id=applicant_id
            )

            expected_filename = config[
                "filename_template"
            ].format(
                applicant_id=applicant_id
            )

            results = retriever.search(
                query=query,
                top_k=5,
            )

            retrieved_filenames = [
                result["filename"]
                for result in results
            ]

            # Determine the rank of the correct document.
            correct_rank = None

            for rank, filename in enumerate(
                retrieved_filenames,
                start=1,
            ):
                if filename == expected_filename:
                    correct_rank = rank
                    break

            evaluation_results.append(
                {
                    "applicant_id": applicant_id,
                    "evidence_type": evidence_type,
                    "query": query,
                    "expected_filename": expected_filename,
                    "top1_filename": retrieved_filenames[0],
                    "correct_rank": correct_rank,
                    "top1_correct": correct_rank == 1,
                    "top3_correct": (
                        correct_rank is not None
                        and correct_rank <= 3
                    ),
                    "top5_correct": (
                        correct_rank is not None
                        and correct_rank <= 5
                    ),
                }
            )

    return pd.DataFrame(
        evaluation_results
    )


# ============================================================
# CALCULATE METRICS
# ============================================================

def calculate_metrics(results):
    """Calculate retrieval accuracy/recall metrics."""

    total = len(results)

    top1 = results[
        "top1_correct"
    ].sum()

    top3 = results[
        "top3_correct"
    ].sum()

    top5 = results[
        "top5_correct"
    ].sum()

    return {
        "total_queries": total,
        "top1_correct": int(top1),
        "top3_correct": int(top3),
        "top5_correct": int(top5),
        "top1_accuracy": top1 / total,
        "top3_recall": top3 / total,
        "top5_recall": top5 / total,
    }


# ============================================================
# METRICS BY EVIDENCE TYPE
# ============================================================

def calculate_per_type_metrics(results):

    rows = []

    for evidence_type, group in results.groupby(
        "evidence_type"
    ):

        rows.append(
            {
                "evidence_type": evidence_type,
                "queries": len(group),
                "top1_accuracy": (
                    group["top1_correct"].mean()
                ),
                "top3_recall": (
                    group["top3_correct"].mean()
                ),
                "top5_recall": (
                    group["top5_correct"].mean()
                ),
            }
        )

    return pd.DataFrame(rows)


# ============================================================
# DISPLAY
# ============================================================

def print_metrics(
    metrics,
    per_type,
):

    print("\n" + "=" * 60)
    print("BM25 RETRIEVAL EVALUATION")
    print("=" * 60)

    print(
        f"\nTotal queries: "
        f"{metrics['total_queries']}"
    )

    print("\nOverall")
    print("-" * 40)

    print(
        f"Top-1 correct: "
        f"{metrics['top1_correct']}"
    )

    print(
        f"Top-1 accuracy: "
        f"{metrics['top1_accuracy']:.4f}"
    )

    print(
        f"Top-3 recall:   "
        f"{metrics['top3_recall']:.4f}"
    )

    print(
        f"Top-5 recall:   "
        f"{metrics['top5_recall']:.4f}"
    )

    print("\nBy Evidence Type")
    print("-" * 40)

    print(
        per_type.to_string(
            index=False
        )
    )


# ============================================================
# MAIN
# ============================================================

if __name__ == "__main__":

    print("Loading applicants...")

    applicants = load_applicants()

    print(
        f"Loaded {len(applicants)} applicants."
    )

    print("Building BM25 index...")

    retriever = BM25Retriever()

    print(
        f"Indexed "
        f"{len(retriever.documents)} documents."
    )

    print(
        "Running 1,200 retrieval queries..."
    )

    results = evaluate_bm25(
        retriever,
        applicants,
    )

    metrics = calculate_metrics(
        results
    )

    per_type = calculate_per_type_metrics(
        results
    )

    print_metrics(
        metrics,
        per_type,
    )

    results.to_csv(
        RESULTS_PATH,
        index=False,
    )

    print(
        f"\nDetailed retrieval results saved to:\n"
        f"{RESULTS_PATH}"
    )
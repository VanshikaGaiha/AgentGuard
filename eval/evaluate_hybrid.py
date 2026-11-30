import sys
from pathlib import Path

# Ensure project root is in sys.path
BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import pandas as pd
from verifiers.retrieval.hybrid import HybridRetriever


# ============================================================
# PROJECT PATHS
# ============================================================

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
    / "hybrid_evaluation_results.csv"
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
# EVALUATE HYBRID RETRIEVAL
# ============================================================

def evaluate_hybrid(retriever, applicants):
    """
    Evaluate Hybrid RRF retrieval across every applicant
    and every evidence type.
    """
    evaluation_results = []
    total_evals = len(applicants) * len(QUERY_TYPES)
    count = 0

    print(f"Beginning Hybrid RRF evaluation across {total_evals} queries...")

    for _, row in applicants.iterrows():
        applicant_id = row["applicant_id"]

        for evidence_type, config in QUERY_TYPES.items():
            query = config["query_template"].format(
                applicant_id=applicant_id
            )

            expected_filename = config["filename_template"].format(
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

            correct_rank = None
            for rank, filename in enumerate(retrieved_filenames, start=1):
                if filename == expected_filename:
                    correct_rank = rank
                    break

            top1_meta = results[0] if results else {}

            evaluation_results.append(
                {
                    "applicant_id": applicant_id,
                    "evidence_type": evidence_type,
                    "query": query,
                    "expected_filename": expected_filename,
                    "top1_filename": retrieved_filenames[0] if retrieved_filenames else None,
                    "top1_rrf_score": top1_meta.get("rrf_score", None),
                    "top1_bm25_rank": top1_meta.get("bm25_rank", None),
                    "top1_dense_rank": top1_meta.get("dense_rank", None),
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

            count += 1
            if count % 200 == 0:
                print(f"Evaluated {count}/{total_evals} queries...")

    return pd.DataFrame(evaluation_results)


# ============================================================
# CALCULATE METRICS
# ============================================================

def calculate_metrics(results):
    """Calculate retrieval accuracy/recall metrics."""
    total = len(results)

    top1 = results["top1_correct"].sum()
    top3 = results["top3_correct"].sum()
    top5 = results["top5_correct"].sum()

    return {
        "total_queries": total,
        "top1_correct": int(top1),
        "top3_correct": int(top3),
        "top5_correct": int(top5),
        "top1_recall": round(top1 / total, 4),
        "top3_recall": round(top3 / total, 4),
        "top5_recall": round(top5 / total, 4),
    }


def main():
    print("=" * 60)
    print("AGENTGUARD HYBRID RETRIEVAL BENCHMARK (BM25 + DENSE RRF)")
    print("=" * 60)

    applicants = load_applicants()
    print(f"Loaded {len(applicants)} applicants ({len(applicants) * len(QUERY_TYPES)} queries).")

    print("\nInitializing Hybrid Retriever...")
    retriever = HybridRetriever()

    results_df = evaluate_hybrid(retriever, applicants)
    results_df.to_csv(RESULTS_PATH, index=False)
    print(f"\nDetailed evaluation results saved to: {RESULTS_PATH}")

    overall_metrics = calculate_metrics(results_df)

    print("\n" + "=" * 60)
    print("OVERALL RETRIEVAL METRICS (1,200 QUERIES)")
    print("=" * 60)
    print(f"Total Queries: {overall_metrics['total_queries']}")
    print(f"Top-1 Recall:  {overall_metrics['top1_recall'] * 100:.2f}% ({overall_metrics['top1_correct']}/{overall_metrics['total_queries']})")
    print(f"Top-3 Recall:  {overall_metrics['top3_recall'] * 100:.2f}% ({overall_metrics['top3_correct']}/{overall_metrics['total_queries']})")
    print(f"Top-5 Recall:  {overall_metrics['top5_recall'] * 100:.2f}% ({overall_metrics['top5_correct']}/{overall_metrics['total_queries']})")

    print("\nMETRICS BY EVIDENCE CATEGORY:")
    for cat in ["income", "loan_amount", "credit_score"]:
        cat_df = results_df[results_df["evidence_type"] == cat]
        cat_metrics = calculate_metrics(cat_df)
        print(f"  [{cat.upper():12s}] Top-1: {cat_metrics['top1_recall']*100:.2f}% | Top-3: {cat_metrics['top3_recall']*100:.2f}% | Top-5: {cat_metrics['top5_recall']*100:.2f}%")


if __name__ == "__main__":
    main()

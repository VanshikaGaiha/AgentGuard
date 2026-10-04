import sys
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from verifiers.retrieval.bm25 import BM25Retriever


# ============================================================
# BUILD RETRIEVER
# ============================================================

print("Building BM25 index...")

retriever = BM25Retriever()

print(
    f"Indexed {len(retriever.documents)} documents."
)


# ============================================================
# TEST QUERY
# ============================================================

query = (
    "credit score for applicant APP-0017"
)

print()

print("=" * 60)
print("QUERY")
print("=" * 60)

print(query)


# ============================================================
# RETRIEVE TOP 5
# ============================================================

results = retriever.search(
    query=query,
    top_k=5,
)


print()

print("=" * 60)
print("TOP 5 BM25 RESULTS")
print("=" * 60)


for result in results:

    print(
        f"\nRank {result['rank']}"
    )

    print(
        f"Score: {result['score']:.4f}"
    )

    print(
        f"File: {result['filename']}"
    )
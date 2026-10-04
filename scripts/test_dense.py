import sys
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from verifiers.retrieval.dense import DenseRetriever


print("Building dense retrieval index...")

retriever = DenseRetriever()

print(
    f"Indexed {len(retriever.documents)} documents."
)


query = (
    "credit score for applicant APP-0017"
)


print()

print("=" * 60)
print("QUERY")
print("=" * 60)

print(query)


results = retriever.search(
    query=query,
    top_k=5,
)


print()

print("=" * 60)
print("TOP 5 DENSE RESULTS")
print("=" * 60)


for result in results:

    print(
        f"\nRank {result['rank']}"
    )

    print(
        f"Similarity: "
        f"{result['score']:.4f}"
    )

    print(
        f"File: {result['filename']}"
    )
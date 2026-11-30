"""
Quick test for Hybrid (RRF) Retriever.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from verifiers.retrieval.hybrid import HybridRetriever


def main():
    print("Initializing Hybrid Retriever (BM25 + Dense RRF)...")
    retriever = HybridRetriever()

    query = "Annual income for applicant APP-0017 verified salary breakdown"
    print(f"\nQuery: {query}")
    print("Running Hybrid Search...")

    results = retriever.search(query=query, top_k=3)
    for res in results:
        print(f"\nFused Rank {res['rank']}:")
        print(f"  File:       {res['filename']}")
        print(f"  RRF Score:  {res['rrf_score']}")
        print(f"  BM25 Rank:  {res['bm25_rank']} (Score: {res['bm25_score']:.3f})")
        print(f"  Dense Rank: {res['dense_rank']} (Score: {res['dense_score']:.3f})")
        print(f"  Snippet:    {res['text'][:120]}...")


if __name__ == "__main__":
    main()

"""
AgentGuard - Hybrid Retriever (Reciprocal Rank Fusion - RRF)
Combines BM25 lexical search (exact keyword/ID matching) and
Dense semantic search (FastEmbed bge-small continuous vectors)
via Reciprocal Rank Fusion:
    RRF_Score(d) = sum_{m in models} [ 1 / (k + rank_m(d)) ]
Default smoothing constant: k = 60
"""

from pathlib import Path
from typing import List, Dict, Any, Optional

from verifiers.retrieval.bm25 import BM25Retriever
from verifiers.retrieval.dense import DenseRetriever


class HybridRetriever:
    """
    Hybrid Retriever combining BM25 and Dense vector search using RRF.
    """

    def __init__(
        self,
        rrf_k: int = 60,
        model_name: str = "BAAI/bge-small-en-v1.5",
        bm25_retriever: Optional[BM25Retriever] = None,
        dense_retriever: Optional[DenseRetriever] = None,
    ):
        self.rrf_k = rrf_k
        self.bm25 = bm25_retriever if bm25_retriever is not None else BM25Retriever()
        self.dense = dense_retriever if dense_retriever is not None else DenseRetriever(model_name=model_name)

    def search(
        self,
        query: str,
        top_k: int = 5,
        candidate_pool: int = 20,
    ) -> List[Dict[str, Any]]:
        """
        Search evidence documents combining lexical and semantic retrieval via RRF.

        Args:
            query: Query string (e.g. claim or applicant document query).
            top_k: Number of fused top results to return.
            candidate_pool: Number of candidate documents retrieved from each engine.

        Returns:
            List of fused results sorted by RRF score descending.
        """
        bm25_results = self.bm25.search(query, top_k=candidate_pool)
        dense_results = self.dense.search(query, top_k=candidate_pool)

        doc_store: Dict[str, Dict[str, Any]] = {}
        rrf_scores: Dict[str, float] = {}
        bm25_ranks: Dict[str, int] = {}
        dense_ranks: Dict[str, int] = {}
        bm25_scores: Dict[str, float] = {}
        dense_scores: Dict[str, float] = {}

        # 1. Accumulate BM25 ranks
        for item in bm25_results:
            fname = item["filename"]
            doc_store[fname] = item
            rank = item["rank"]
            bm25_ranks[fname] = rank
            bm25_scores[fname] = item["score"]
            rrf_scores[fname] = rrf_scores.get(fname, 0.0) + (1.0 / (self.rrf_k + rank))

        # 2. Accumulate Dense ranks
        for item in dense_results:
            fname = item["filename"]
            if fname not in doc_store:
                doc_store[fname] = item
            rank = item["rank"]
            dense_ranks[fname] = rank
            dense_scores[fname] = item["score"]
            rrf_scores[fname] = rrf_scores.get(fname, 0.0) + (1.0 / (self.rrf_k + rank))

        # 3. Sort by RRF score descending
        sorted_fnames = sorted(rrf_scores.keys(), key=lambda fn: rrf_scores[fn], reverse=True)

        final_results = []
        for rank, fname in enumerate(sorted_fnames[:top_k], start=1):
            doc = doc_store[fname]
            final_results.append({
                "rank": rank,
                "filename": fname,
                "path": doc["path"],
                "text": doc["text"],
                "rrf_score": round(rrf_scores[fname], 6),
                "bm25_rank": bm25_ranks.get(fname, None),
                "bm25_score": bm25_scores.get(fname, None),
                "dense_rank": dense_ranks.get(fname, None),
                "dense_score": dense_scores.get(fname, None),
            })

        return final_results

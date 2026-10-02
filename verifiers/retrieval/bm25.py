from pathlib import Path
import re

from rank_bm25 import BM25Okapi


# ============================================================
# PROJECT PATHS
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent.parent

EVIDENCE_DIR = BASE_DIR / "data" / "evidence"


# ============================================================
# TOKENIZATION
# ============================================================

def tokenize(text):
    """
    Convert text into simple lowercase tokens for BM25.

    Example:
    'Credit Score: 900'
        ->
    ['credit', 'score', '900']
    """

    return re.findall(
        r"[a-zA-Z0-9]+",
        text.lower(),
    )


# ============================================================
# LOAD EVIDENCE CORPUS
# ============================================================

def load_evidence_corpus():
    """
    Load every .txt evidence document from the evidence folder.
    """

    documents = []

    for path in EVIDENCE_DIR.rglob("*.txt"):

        text = path.read_text(
            encoding="utf-8"
        )

        documents.append(
            {
                "path": path,
                "filename": path.name,
                "text": text,
            }
        )

    return documents


# ============================================================
# BM25 RETRIEVER
# ============================================================

class BM25Retriever:
    """
    BM25 lexical retriever over the complete evidence corpus.
    """

    def __init__(self):

        self.documents = load_evidence_corpus()

        if not self.documents:
            raise ValueError(
                "No evidence documents were found."
            )

        self.tokenized_corpus = [
            tokenize(document["text"])
            for document in self.documents
        ]

        self.index = BM25Okapi(
            self.tokenized_corpus
        )


    # --------------------------------------------------------
    # SEARCH
    # --------------------------------------------------------

    def search(
        self,
        query,
        top_k=5,
    ):
        """
        Search the evidence corpus using BM25.
        """

        query_tokens = tokenize(query)

        scores = self.index.get_scores(
            query_tokens
        )

        ranked_indices = sorted(
            range(len(scores)),
            key=lambda index: scores[index],
            reverse=True,
        )[:top_k]

        results = []

        for rank, index in enumerate(
            ranked_indices,
            start=1,
        ):

            document = self.documents[index]

            results.append(
                {
                    "rank": rank,
                    "score": float(scores[index]),
                    "filename": document["filename"],
                    "path": str(document["path"]),
                    "text": document["text"],
                }
            )

        return results
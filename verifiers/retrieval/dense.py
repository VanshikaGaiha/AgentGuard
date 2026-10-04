import os
from pathlib import Path
import re

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

import numpy as np
from fastembed import TextEmbedding


# ============================================================
# PROJECT PATHS
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent.parent

EVIDENCE_DIR = BASE_DIR / "data" / "evidence"


# ============================================================
# LOAD EVIDENCE CORPUS
# ============================================================

def load_evidence_corpus():
    """Load every evidence document."""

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
# NORMALIZE VECTOR
# ============================================================

def normalize(vector):
    """Convert a vector to unit length."""

    norm = np.linalg.norm(vector)

    if norm == 0:
        return vector

    return vector / norm


# ============================================================
# DENSE RETRIEVER
# ============================================================

class DenseRetriever:
    """
    Semantic evidence retriever using local embeddings
    and cosine similarity.
    """

    def __init__(
        self,
        model_name="BAAI/bge-small-en-v1.5",
    ):

        self.documents = load_evidence_corpus()

        if not self.documents:
            raise ValueError(
                "No evidence documents were found."
            )

        print(
            f"Loading embedding model: {model_name}"
        )

        self.model = TextEmbedding(
            model_name=model_name
        )

        print(
            "Generating evidence embeddings..."
        )

        document_texts = [
            document["text"]
            for document in self.documents
        ]

        embeddings = list(
            self.model.embed(
                document_texts
            )
        )

        self.embeddings = np.array(
            [
                normalize(
                    np.asarray(
                        embedding,
                        dtype=np.float32,
                    )
                )
                for embedding in embeddings
            ]
        )


    # --------------------------------------------------------
    # SEARCH
    # --------------------------------------------------------

    def search(
        self,
        query,
        top_k=5,
    ):
        """Retrieve semantically similar evidence documents."""

        query_embedding = next(
            self.model.embed([query])
        )

        query_embedding = normalize(
            np.asarray(
                query_embedding,
                dtype=np.float32,
            )
        )

        # Because vectors are normalized,
        # dot product == cosine similarity.
        similarities = (
            self.embeddings
            @ query_embedding
        )

        ranked_indices = np.argsort(
            similarities
        )[::-1][:top_k]

        results = []

        for rank, index in enumerate(
            ranked_indices,
            start=1,
        ):

            document = self.documents[index]

            results.append(
                {
                    "rank": rank,
                    "score": float(
                        similarities[index]
                    ),
                    "filename": document[
                        "filename"
                    ],
                    "path": str(
                        document["path"]
                    ),
                    "text": document["text"],
                }
            )

        return results
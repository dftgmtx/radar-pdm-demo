"""Retrieval over the (fictional) maintenance manual.

Chunks = '## ' sections, each with a citable section id like "2.3".
Uses local embeddings from the LLM server when available; falls back to
TF-IDF keyword search so the demo still works if the embedding model is
missing. Embeddings are cached on disk and rebuilt when the manual changes.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from . import llm
from .config import settings


class ManualIndex:
    def __init__(self, manual_dir: Path) -> None:
        self.chunks = []
        for path in sorted(manual_dir.glob("*.md")):
            text = path.read_text(encoding="utf-8")
            for block in re.split(r"\n(?=## )", text):
                if not block.startswith("## "):
                    continue
                title = block.splitlines()[0][3:].strip()
                sec = title.split()[0]
                self.chunks.append({"section": sec, "title": title, "text": block.strip(), "source": path.name})
        corpus = [c["text"] for c in self.chunks]
        self.tfidf = TfidfVectorizer(stop_words="english", ngram_range=(1, 2)).fit(corpus)
        self.tfidf_matrix = self.tfidf.transform(corpus)
        self.emb = None
        self.method = "keyword (TF-IDF)"
        self._try_embeddings(manual_dir)

    def _try_embeddings(self, manual_dir: Path) -> None:
        corpus = [c["text"] for c in self.chunks]
        key = hashlib.sha256(("\n".join(corpus) + settings.embed_model).encode()).hexdigest()[:16]
        cache = manual_dir.parent / "index" / f"manual_{key}.npy"
        try:
            if cache.exists():
                self.emb = np.load(cache)
            else:
                vecs = np.array(llm.embed([f"search_document: {t}" for t in corpus]), dtype=np.float32)
                self.emb = vecs / np.linalg.norm(vecs, axis=1, keepdims=True)
                cache.parent.mkdir(parents=True, exist_ok=True)
                np.save(cache, self.emb)
            self.method = f"embeddings ({settings.embed_model})"
        except Exception:
            self.emb = None  # stay on keyword search

    def search(self, query: str, k: int = 4) -> list[dict]:
        if self.emb is None:  # retry once the embedding model shows up
            self._try_embeddings(settings.data_dir / "manual")
        if self.emb is not None:
            try:
                q = np.array(llm.embed([f"search_query: {query}"])[0], dtype=np.float32)
                scores = self.emb @ (q / np.linalg.norm(q))
            except Exception:
                scores = (self.tfidf_matrix @ self.tfidf.transform([query]).T).toarray().ravel()
        else:
            scores = (self.tfidf_matrix @ self.tfidf.transform([query]).T).toarray().ravel()
        order = np.argsort(-scores)[:k]
        return [{**self.chunks[i], "score": round(float(scores[i]), 3)} for i in order]

"""Baseline topic modelling non supervisionato: BERTopic con parametri di default.

Dipendenze pesanti (requirements-train.txt). Si addestra sui testi stessi del dataset (come in
RDI, dove il topic modelling è non supervisionato sul dataset fornito)."""
from __future__ import annotations

from reptech_ml.eval.text import STOPWORDS_IT

DEFAULT_EMBEDDING = "paraphrase-multilingual-MiniLM-L12-v2"


class BERTopicDefaultBaseline:
    task = "topic_unsup"

    def __init__(self, embedding_model: str = DEFAULT_EMBEDDING, *, min_topic_size: int = 10,
                 embeddings=None, seed: int = 42):
        self.version = f"baseline-bertopic:{embedding_model}"
        self.embedding_model = embedding_model
        self.min_topic_size = min_topic_size
        self.embeddings = embeddings          # precalcolati (test/riuso), altrimenti calcolati
        self.seed = seed
        self.topics_words: dict = {}

    def predict(self, texts: list[str], extra: list[dict]) -> list[dict]:
        from bertopic import BERTopic
        from sklearn.feature_extraction.text import CountVectorizer
        from umap import UMAP

        docs = [(t or "").replace("[ENTE_TARGET]", " ").replace("[ENTE_ALTRO]", " ") for t in texts]
        vectorizer = CountVectorizer(stop_words=sorted(STOPWORDS_IT), token_pattern=r"(?u)\b[^\W\d_]{3,}\b",
                                     lowercase=True)
        umap = UMAP(n_neighbors=15, n_components=5, min_dist=0.0, metric="cosine", random_state=self.seed)
        model = BERTopic(embedding_model=None if self.embeddings is not None else self.embedding_model,
                         vectorizer_model=vectorizer, umap_model=umap,
                         min_topic_size=self.min_topic_size, language="multilingual")
        topics, _ = model.fit_transform(docs, embeddings=self.embeddings)
        self.topics_words = {tid: [w for w, _ in (model.get_topic(tid) or [])]
                             for tid in set(topics) if tid != -1}
        return [{"topic": int(tid) if tid != -1 else "__none__",
                 "evidence": ", ".join(self.topics_words.get(tid, [])[:5])} for tid in topics]

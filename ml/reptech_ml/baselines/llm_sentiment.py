"""Baseline sentiment via LLM: riusa l'etichettatore di distillazione (stesso prompt, stesse
linee guida). Misura il "tetto LLM" ed è il futuro backend `llm` del router del task sentiment."""
from __future__ import annotations

from reptech_ml.corpus import CorpusRecord
from reptech_ml.labeling.distill import LiteLLMLabeler
from reptech_ml.labels import CLASS_VALUES, SENTIMENT_CLASSES, coherent_score


def _source(e: dict) -> str:
    return "news" if str(e.get("fonte") or "").strip().lower() == "news" else "post"


class LLMSentimentBaseline:
    task = "sentiment"

    def __init__(self, model: str, *, labeler=None, retries: int = 1, batch_size: int = 20):
        self.version = f"baseline-llm:{model}"
        self.labeler = labeler or LiteLLMLabeler(model, batch_size=batch_size)
        self.retries = retries
        self.fallbacks = 0     # testi rimasti senza risposta valida → "neutro" (da riportare)

    def predict(self, texts: list[str], extra: list[dict]) -> list[dict]:
        recs = [CorpusRecord(uid=str(i), source_type=_source(e), channel=None, lang=None,
                             published_at=None, author_pseudo=None, text=t, text_masked=t,
                             target_entity=None, mention_kind=None, tool_sentiment=None)
                for i, (t, e) in enumerate(zip(texts, extra))]
        labels = {}
        bs = self.labeler.batch_size
        pending = recs
        for _ in range(self.retries + 1):
            for i in range(0, len(pending), bs):
                for lbl in self.labeler.label(pending[i:i + bs], []):
                    if lbl is not None:
                        labels[lbl.uid] = lbl
            pending = [r for r in recs if r.uid not in labels]
            if not pending:
                break
        out = []
        for r in recs:
            lbl = labels.get(r.uid)
            if lbl is None:
                self.fallbacks += 1
                out.append({"sentiment": "neutro", "score": 0.0, "evidence": "fallback: nessuna risposta valida"})
                continue
            raw = CLASS_VALUES[SENTIMENT_CLASSES.index(lbl.sentiment)]
            out.append({"sentiment": lbl.sentiment, "score": coherent_score(lbl.sentiment, raw, r.source_type),
                        "evidence": lbl.rationale or ""})
        return out

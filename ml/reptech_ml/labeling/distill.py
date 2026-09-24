"""Distillazione: due LLM etichettano il corpus in modo indipendente, poi `merge` pesa l'accordo.

- Output append-only per etichettatore e versione di prompt: `<out_dir>/<labeler>__<ver>.jsonl`.
- `resume`: gli uid già etichettati si saltano (job lunghi e interrompibili).
- Parsing difensivo: una risposta illeggibile invalida il batch (ritentabile), un elemento
  invalido invalida solo quell'elemento.
- Gli LLM esterni si usano SOLO qui, in sviluppo, su dati di training: mai sui dati della Banca.
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Protocol

from reptech_ml.corpus import CorpusRecord
from reptech_ml.dictionaries import Topic
from reptech_ml.labeling.prompts import PROMPT_VERSION, build_messages
from reptech_ml.labels import SENTIMENT_CLASSES, normalize_label

_NONE_TOPICS = {"", "nessuno", "none", "null", "__none__"}


@dataclass
class Label:
    uid: str
    labeler: str
    prompt_version: str
    sentiment: str | None
    rationale: str | None
    topics: tuple[str, ...]
    interlocution: bool | None


@dataclass
class TrainingExample:
    uid: str
    sentiment: str
    weight: float
    topics: dict[str, float] = field(default_factory=dict)   # topic → peso
    interlocution: bool | None = None


class Labeler(Protocol):
    name: str
    batch_size: int

    def label(self, batch: list[CorpusRecord], topics: list[Topic]) -> list[Label | None]: ...


def _first_json_array(out: str):
    dec = json.JSONDecoder()
    for m in re.finditer(r"\[", out or ""):
        try:
            value, _ = dec.raw_decode(out, m.start())
        except json.JSONDecodeError:
            continue
        if isinstance(value, list):
            return value
    return None


def parse_response(out: str, batch: list[CorpusRecord], topics: list[Topic],
                   labeler: str) -> list[Label | None]:
    arr = _first_json_array(out)
    n = len(batch)
    if not isinstance(arr, list):
        return [None] * n
    known = {t.id for t in topics}
    by_i: dict[int, dict] = {}
    for obj in arr:
        if isinstance(obj, dict) and isinstance(obj.get("i"), int) and 1 <= obj["i"] <= n:
            by_i.setdefault(obj["i"], obj)
    if not by_i and len(arr) == n and all(isinstance(o, dict) for o in arr):
        by_i = {i: o for i, o in enumerate(arr, 1)}            # tollera l'assenza di "i"
    labels: list[Label | None] = []
    for i, rec in enumerate(batch, 1):
        obj = by_i.get(i)
        try:
            sentiment = normalize_label(str(obj["sentiment"])) if obj else None
        except (ValueError, KeyError):
            sentiment = None
        if obj is None or sentiment is None:
            labels.append(None)
            continue
        raw_topics = obj.get("topics") or []
        if isinstance(raw_topics, str):
            raw_topics = [raw_topics]
        tps = tuple(dict.fromkeys(
            t for t in (str(x).strip() for x in raw_topics) if t in known and t not in _NONE_TOPICS))
        inter = obj.get("interlocution")
        inter = inter if isinstance(inter, bool) and rec.source_type == "post" else None
        rationale = obj.get("rationale")
        labels.append(Label(uid=rec.uid, labeler=labeler, prompt_version=PROMPT_VERSION,
                            sentiment=sentiment, rationale=str(rationale)[:300] if rationale else None,
                            topics=tps[:3], interlocution=inter))
    return labels


class LiteLLMLabeler:
    def __init__(self, model: str, batch_size: int = 10, timeout: float = 120.0):
        self.name = model
        self.model = model
        self.batch_size = batch_size
        self.timeout = timeout

    def label(self, batch: list[CorpusRecord], topics: list[Topic]) -> list[Label | None]:
        from app.ingest.ai.llm import complete  # lazy: niente rete/import pesanti nei test

        messages = build_messages([(r.source_type, r.text_masked) for r in batch], topics)
        try:
            out = complete(messages, model=self.model, timeout=self.timeout)
        except Exception:  # noqa: BLE001 — errore del provider: batch ritentabile al prossimo run
            return [None] * len(batch)
        return parse_response(out, batch, topics, self.name)


class FakeLabeler:
    """Etichettatore deterministico per i test: `fn(record) -> (sentiment, topics, interlocution)`."""

    def __init__(self, name: str = "fake", fn: Callable | None = None, batch_size: int = 4,
                 fail_uids: Iterable[str] = ()):
        self.name, self.batch_size = name, batch_size
        self.fn = fn or (lambda r: ("neutro", (), None))
        self.fail_uids = set(fail_uids)
        self.calls = 0

    def label(self, batch, topics):
        self.calls += 1
        out = []
        for r in batch:
            if r.uid in self.fail_uids:
                out.append(None)
                continue
            s, t, inter = self.fn(r)
            out.append(Label(r.uid, self.name, PROMPT_VERSION, s, None, tuple(t), inter))
        return out


def labels_path(out_dir: str | Path, labeler: str) -> Path:
    safe = re.sub(r"[^\w.-]+", "_", labeler)
    return Path(out_dir) / f"{safe}__{PROMPT_VERSION}.jsonl"


def read_labels(path: str | Path) -> dict[str, Label]:
    p = Path(path)
    if not p.exists():
        return {}
    out = {}
    with p.open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                d = json.loads(line)
                d["topics"] = tuple(d["topics"])
                out[d["uid"]] = Label(**d)
    return out


def distill(records: list[CorpusRecord], labelers: list[Labeler], topics: list[Topic],
            out_dir: str | Path, *, resume: bool = True) -> dict:
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    summary = {}
    for lab in labelers:
        path = labels_path(out_dir, lab.name)
        done = set(read_labels(path)) if resume else set()
        todo = [r for r in records if r.uid not in done]
        labeled = failed = 0
        with path.open("a" if resume else "w", encoding="utf-8") as f:
            for start in range(0, len(todo), lab.batch_size):
                batch = todo[start:start + lab.batch_size]
                for lbl in lab.label(batch, topics):
                    if lbl is None:
                        failed += 1
                        continue
                    d = asdict(lbl)
                    d["topics"] = list(lbl.topics)
                    f.write(json.dumps(d, ensure_ascii=False) + "\n")
                    labeled += 1
                f.flush()
        summary[lab.name] = {"labeled": labeled, "failed": failed, "skipped": len(records) - len(todo)}
    return summary


def _idx(c: str) -> int:
    return SENTIMENT_CLASSES.index(c)


def merge(a: dict[str, Label], b: dict[str, Label]) -> tuple[list[TrainingExample], list[str]]:
    """Unisce le etichette di due LLM.

    Sentiment: uguale → peso 1; classi adiacenti → la meno estrema (più vicina a "neutro"),
    peso 0.5; distanza ≥ 2 → revisione umana. Interlocuzione discordante → revisione.
    Topic: condivisi peso 1, presenti in uno solo peso 0.5.
    Ritorna (esempi di training, uid da rivedere). Gli uid etichettati da uno solo si ignorano.
    """
    examples, review = [], []
    for uid in sorted(set(a) & set(b)):
        la, lb = a[uid], b[uid]
        if la.sentiment is None or lb.sentiment is None:
            continue
        ia, ib = _idx(la.sentiment), _idx(lb.sentiment)
        dist = abs(ia - ib)
        inter_conflict = (la.interlocution is not None and lb.interlocution is not None
                          and la.interlocution != lb.interlocution)
        if dist >= 2 or inter_conflict:
            review.append(uid)
            continue
        if dist == 0:
            sentiment, weight = la.sentiment, 1.0
        else:
            sentiment = min((la.sentiment, lb.sentiment), key=lambda c: abs(_idx(c) - 2))
            weight = 0.5
        shared = set(la.topics) & set(lb.topics)
        topics = {t: (1.0 if t in shared else 0.5) for t in dict.fromkeys(la.topics + lb.topics)}
        inter = la.interlocution if la.interlocution is not None else lb.interlocution
        examples.append(TrainingExample(uid, sentiment, weight, topics, inter))
    return examples, review

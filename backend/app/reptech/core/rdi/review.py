"""Casi incerti da rivedere dopo il giro ed elementi per valutarli (Classificazione testi, passo 3).

Funzioni pure chiamate dal runner a fine di ogni task con ciò che il runner ha già calcolato (probabilità
del miglior motore locale, risposte grezze dell'LLM, embedding): nulla si ricalcola. Le strutture
restituite sono JSON e si salvano in `rdi_run.review`. numpy/scikit-learn si importano solo quando servono.

Forma di un task: {"criterion": str, "found": int, "cases": [caso, ...]} con al più MAX_CASES casi, dal più
incerto. Forma di un caso: {"index", "post_id", "text", "model", "uncertainty" (0-1), "disagreement",
"reasons", "evidence"}.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Sequence

TASKS = ("sentiment", "topic", "topic_modeling")
TASK_LABEL = {"sentiment": "Task 1 — sentiment", "topic": "Task 2 — topic analysis",
              "topic_modeling": "Task 3 — topic modeling"}
MAX_CASES = 200
N_SIMILAR = 3
TEXT_CHARS = 1500
SNIPPET_CHARS = 300

Neighbors = Callable[[list[int]], dict[int, list[dict]]]


@dataclass
class ReviewParams:
    margin: float = 0.15
    band: float = 0.10
    tm_sim: float = 0.30


def _r(x) -> float:
    return round(float(x), 4)


def criterion(task: str, p: ReviewParams) -> str:
    if task == "sentiment":
        return (f"margine fra le due classi più probabili sotto {p.margin:.2f}, oppure motore locale e LLM "
                "in disaccordo")
    if task == "topic":
        return (f"almeno un topic con probabilità entro ±{p.band:.2f} dalla propria soglia, disaccordo fra motore "
                "locale e LLM su almeno un topic, oppure post senza topic")
    return f"post outlier (-1) o con similarità al centro del proprio topic sotto {p.tm_sim:.2f}"


def empty(task: str, p: ReviewParams, error: str | None = None) -> dict:
    out: dict = {"criterion": criterion(task, p), "found": 0, "cases": []}
    if error:
        out["error"] = error
    return out


def _finish(task: str, p: ReviewParams, cases: list[dict]) -> dict:
    cases.sort(key=lambda c: (-c["uncertainty"], not c["disagreement"], c["index"]))
    return {"criterion": criterion(task, p), "found": len(cases), "cases": cases[:MAX_CASES]}


def _attach_similar(cases: list[dict], neighbors: Neighbors | None) -> None:
    if not cases or neighbors is None:
        return
    near = neighbors([c["index"] for c in cases])
    for c in cases:
        c["evidence"]["similar"] = near.get(c["index"], [])


def similarity(train_texts, query_texts, emb_tr=None, emb_q=None):
    """(n_query, n_train): coseno sugli embedding se ci sono, altrimenti TF-IDF di caratteri (come l'LLM)."""
    from app.reptech.core.rdi.llm import similarity as _sim
    return _sim(train_texts, query_texts, emb_tr, emb_q)


def nearest_train(query_idx: Sequence[int], sim, train_texts: Sequence[str], train_labels: Sequence,
                  k: int = N_SIMILAR) -> dict[int, list[dict]]:
    """I k post del training più simili a ciascun post del test indicato, con la loro etichetta."""
    import numpy as np
    out: dict[int, list[dict]] = {}
    for q in query_idx:
        row = np.asarray(sim[q])
        out[q] = [{"text": str(train_texts[j])[:SNIPPET_CHARS], "label": train_labels[j], "similarity": _r(row[j])}
                  for j in np.argsort(-row)[:k]]
    return out


# --- Task 1 -----------------------------------------------------------------------------------

def sentiment_cases(ids: Sequence[str], texts: Sequence[str], final: Sequence[str], classes: Sequence[str],
                    proba, local_pred: Sequence[str] | None, llm_pred: Sequence | None,
                    neighbors: Neighbors | None, p: ReviewParams) -> dict:
    """`proba` (n, k) e `local_pred` del miglior motore locale; `llm_pred` le risposte grezze dell'LLM
    (None = LLM non usato, elemento None = nessuna risposta valida per quel post)."""
    cases: list[dict] = []
    for i, pid in enumerate(ids):
        probs = {c: _r(v) for c, v in zip(classes, proba[i])} if proba is not None else {}
        top = sorted(probs.values(), reverse=True)
        margin = top[0] - top[1] if len(top) >= 2 else None
        loc = local_pred[i] if local_pred is not None else None
        llm = llm_pred[i] if llm_pred is not None else None
        disagree = loc is not None and llm is not None and loc != llm
        close = margin is not None and margin < p.margin
        if not (close or disagree):
            continue
        cases.append({
            "index": i, "post_id": pid, "text": str(texts[i])[:TEXT_CHARS], "model": final[i],
            "uncertainty": _r(1 - margin) if margin is not None else 1.0, "disagreement": disagree,
            "reasons": (["margine"] if close else []) + (["disaccordo"] if disagree else []),
            "evidence": {"probabilities": probs, "margin": _r(margin) if margin is not None else None,
                         "local": {"label": loc, "probability": probs.get(loc)} if loc is not None else None,
                         "llm": {"label": llm} if llm is not None else None,
                         "rationale": None, "similar": []}})
    res = _finish("sentiment", p, cases)
    _attach_similar(res["cases"], neighbors)
    return res


# --- Task 2 -----------------------------------------------------------------------------------

def topic_cases(ids: Sequence[str], texts: Sequence[str], final: Sequence[Sequence[str]], labels: Sequence[str],
                thresholds: Sequence[float], proba, local_pred: Sequence | None, llm_pred: Sequence | None, tax,
                neighbors: Neighbors | None, p: ReviewParams) -> dict:
    """`labels`/`thresholds`/`proba` del miglior motore locale (soglia per topic); `final` i topic consegnati."""
    cases: list[dict] = []
    for i, pid in enumerate(ids):
        rows = ([(lab, float(v), float(t)) for lab, v, t in zip(labels, proba[i], thresholds)]
                if proba is not None and len(labels) else [])
        gap = min((abs(v - t) for _, v, t in rows), default=None)
        near = gap is not None and gap <= p.band
        loc = list(local_pred[i]) if local_pred is not None else None
        # l'LLM può omettere i genitori obbligatori: si chiude come i topic consegnati prima di confrontare
        llm = tax.close(llm_pred[i]) if llm_pred is not None and llm_pred[i] is not None else None
        disagree = loc is not None and llm is not None and set(loc) != set(llm)
        no_topic = not final[i]
        if not (near or disagree or no_topic):
            continue
        chosen = set(final[i]) | set(llm or [])
        cands = sorted((r for r in rows if r[1] >= r[2] - p.band or r[0] in chosen), key=lambda r: -r[1])[:8]
        listed = {r[0] for r in cands}
        cands += [(lab, None, None) for lab in final[i] if lab not in listed]   # es. scelti solo dall'LLM
        inherited: list[str] = []
        for lab in final[i]:
            for anc in tax.required_ancestors(lab):
                if anc in final[i] and anc not in inherited:
                    inherited.append(anc)
        cases.append({
            "index": i, "post_id": pid, "text": str(texts[i])[:TEXT_CHARS], "model": list(final[i]),
            "uncertainty": _r(max(0.0, 1.0 - gap)) if gap is not None else 1.0, "disagreement": disagree,
            "reasons": (["vicino alla soglia"] if near else []) + (["disaccordo"] if disagree else [])
                       + (["senza topic"] if no_topic else []),
            "evidence": {"candidates": [{"topic": lab, "probability": _r(v) if v is not None else None,
                                         "threshold": _r(t) if t is not None else None} for lab, v, t in cands],
                         "llm_topics": llm, "inherited": inherited, "rationale": None, "similar": []}})
    res = _finish("topic", p, cases)
    _attach_similar(res["cases"], neighbors)
    return res


# --- Task 3 -----------------------------------------------------------------------------------

def doc_vectors(texts: Sequence[str], emb=None):
    """Vettori normalizzati dei post: gli embedding del giro se ci sono, altrimenti TF-IDF di caratteri."""
    import numpy as np
    if emb is not None:
        m = np.asarray(emb, dtype="float32")
    else:
        from sklearn.feature_extraction.text import TfidfVectorizer
        m = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True).fit_transform(
            list(texts)).toarray().astype("float32")
    return m / np.clip(np.linalg.norm(m, axis=1, keepdims=True), 1e-12, None)


def tm_cases(ids: Sequence[str], texts: Sequence[str], assignments: Sequence[int], words: dict[int, list[str]],
             names: dict[int, str], vectors, p: ReviewParams) -> dict:
    """Outlier e post con similarità al centroide del proprio topic sotto `p.tm_sim` (si usa la similarità e
    non la probabilità di BERTopic, che il giro non calcola per non rallentare)."""
    import numpy as np
    V = np.asarray(vectors, dtype="float32")
    topics = sorted(words)
    pos = {t: k for k, t in enumerate(topics)}
    members = {t: [i for i, a in enumerate(assignments) if int(a) == t] for t in topics}
    if topics:
        C = np.stack([V[members[t]].mean(0) if members[t] else np.zeros(V.shape[1], dtype="float32")
                      for t in topics])
        C = C / np.clip(np.linalg.norm(C, axis=1, keepdims=True), 1e-12, None)
        S = V @ C.T
    else:
        S = np.zeros((len(ids), 0), dtype="float32")

    def ref(t: int, i: int) -> dict:
        return {"id": int(t), "name": names.get(t, ""), "keywords": list(words.get(t, [])),
                "similarity": _r(S[i, pos[t]]) if t in pos else None}

    cases: list[dict] = []
    for i, pid in enumerate(ids):
        a = int(assignments[i])
        own = float(S[i, pos[a]]) if a in pos else None
        if a != -1 and own is not None and own >= p.tm_sim:
            continue
        order = [topics[k] for k in np.argsort(-S[i], kind="stable")] if topics else []
        proposed = a if a in pos else (order[0] if order else None)
        reps = []
        if proposed is not None:
            best = sorted((j for j in members[proposed] if j != i), key=lambda j: -S[j, pos[proposed]])[:N_SIMILAR]
            reps = [{"post_id": ids[j], "text": str(texts[j])[:SNIPPET_CHARS]} for j in best]
        cases.append({
            "index": i, "post_id": pid, "text": str(texts[i])[:TEXT_CHARS], "model": a,
            "uncertainty": 1.0 if own is None else _r(1 - own), "disagreement": False,
            "reasons": ["outlier"] if a == -1 else ["appartenenza debole"],
            "evidence": {"topic": ref(a, i) if a != -1 else {"id": -1, "name": "outlier", "keywords": [],
                                                              "similarity": None},
                         "nearest": [ref(t, i) for t in order if t != a][:2], "representatives": reps}})
    return _finish("topic_modeling", p, cases)

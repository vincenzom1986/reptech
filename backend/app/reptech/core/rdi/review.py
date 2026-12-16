"""Casi incerti da rivedere dopo il giro ed elementi per valutarli (Classificazione testi, passo 3).

Funzioni pure chiamate dal runner a fine di ogni task con ciò che il runner ha già calcolato (probabilità
del miglior motore locale, risposte grezze dell'LLM, embedding): nulla si ricalcola. Le strutture
restituite sono JSON e si salvano in `rdi_run.review`. numpy/scikit-learn si importano solo quando servono.

Forma di un task: {"criterion": str, "found": int, "cases": [caso, ...]} con al più MAX_CASES casi, dal più
incerto. Forma di un caso: {"index", "post_id", "text", "model", "uncertainty" (0-1), "disagreement",
"reasons", "evidence"}.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Callable, Sequence

TASKS = ("sentiment", "topic", "topic_modeling")
TASK_LABEL = {"sentiment": "Task 1 — sentiment", "topic": "Task 2 — topic analysis",
              "topic_modeling": "Task 3 — topic modeling"}
MAX_CASES = 200
N_SIMILAR = 3
TEXT_CHARS = 1500
SNIPPET_CHARS = 300
TM_SINGLE = "gruppo di un solo post"
TM_FAR, TM_RANDOM = "controllo: meno vicino", "controllo: a caso"

Neighbors = Callable[[list[int]], dict[int, list[dict]]]


@dataclass
class ReviewParams:
    margin: float = 0.15
    band: float = 0.15                  # topic: banda relativa alla soglia (|p−t| / t)
    tm_sim: float = 0.30
    tm_quota: float = 0.05              # topic modeling: campione di controllo di ogni gruppo
    seed: int = 42                      # per la parte casuale del campione


def _r(x) -> float:
    return round(float(x), 4)


def criterion(task: str, p: ReviewParams) -> str:
    if task == "sentiment":
        return (f"margine fra le due classi più probabili sotto {p.margin:.2f}, oppure motore locale e LLM "
                "in disaccordo")
    if task == "topic":
        return (f"topic scelto più debole o escluso più forte entro il {p.band:.0%} della propria soglia, "
                "disaccordo fra motore locale e LLM su almeno un topic, oppure post senza topic")
    sample = (f"; in più un campione di controllo del {p.tm_quota:.0%} di ogni gruppo, metà fra i post meno vicini e "
              "metà a caso, che non vuol dire che siano sbagliati") if p.tm_quota > 0 else ""
    return (f"post fuori dai gruppi (-1), post con similarità al proprio gruppo sotto {p.tm_sim:.2f}, post vicini a un "
            f"altro gruppo almeno quanto al proprio, gruppi di un solo post{sample}")


def empty(task: str, p: ReviewParams, error: str | None = None) -> dict:
    out: dict = {"criterion": criterion(task, p), "found": 0, "cases": []}
    if error:
        out["error"] = error
    return out


def _finish(task: str, p: ReviewParams, cases: list[dict]) -> dict:
    cases.sort(key=lambda c: (-c["uncertainty"], not c["disagreement"], c["index"]))
    return {"criterion": criterion(task, p), "found": len(cases), "by_reason": _by_reason(cases),
            "cases": cases[:MAX_CASES]}


def _by_reason(cases: list[dict]) -> dict:
    """Quanti casi per motivo, contati prima del limite (un caso può avere più motivi)."""
    return dict(Counter(r for c in cases for r in c["reasons"]))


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


def _top_k(row, k: int):
    """Indici dei k valori più alti di `row`, dal più alto (a parità, indice più basso)."""
    import numpy as np
    if k >= row.shape[0]:
        cand = np.arange(row.shape[0])
    else:
        cand = np.argpartition(-row, k - 1)[:k]
    return sorted(cand.tolist(), key=lambda j: (-row[j], j))


def _similar(row, train_texts: Sequence[str], train_labels: Sequence, k: int) -> list[dict]:
    return [{"text": str(train_texts[j])[:SNIPPET_CHARS], "label": train_labels[j], "similarity": _r(row[j])}
            for j in _top_k(row, k)]


def nearest_train(query_idx: Sequence[int], sim, train_texts: Sequence[str], train_labels: Sequence,
                  k: int = N_SIMILAR) -> dict[int, list[dict]]:
    """I k post del training più simili a ciascun post del test indicato, con la loro etichetta."""
    import numpy as np
    return {q: _similar(np.asarray(sim[q]), train_texts, train_labels, k) for q in query_idx}


def train_neighbors(train_texts: Sequence[str], train_labels: Sequence, query_texts: Sequence[str],
                    emb_tr=None, emb_q=None, k: int = N_SIMILAR, block: int = 512) -> Neighbors:
    """Come `nearest_train(q, similarity(...))` ma senza la matrice completa test × training: calcola la
    similarità solo per i post chiesti (i casi rimasti dopo il limite), a blocchi di `block` righe in float32.
    Stessa misura di `similarity`: prodotto scalare sugli embedding, altrimenti TF-IDF di caratteri adattato
    sul training."""
    import numpy as np

    def run(query_idx: list[int]) -> dict[int, list[dict]]:
        q_idx = list(query_idx)
        if not q_idx or not len(train_texts):
            return {q: [] for q in q_idx}
        if emb_tr is not None and emb_q is not None:
            T = np.asarray(emb_tr, dtype="float32")
            Q = np.asarray(emb_q, dtype="float32")[q_idx]
        else:
            from sklearn.feature_extraction.text import TfidfVectorizer
            v = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True,
                                dtype=np.float32).fit(list(train_texts))
            T = v.transform(list(train_texts))
            Q = v.transform([query_texts[q] for q in q_idx])
        out: dict[int, list[dict]] = {}
        for start in range(0, len(q_idx), block):
            S = Q[start:start + block] @ T.T
            S = np.asarray(S.toarray() if hasattr(S, "toarray") else S, dtype="float32")
            for r, q in enumerate(q_idx[start:start + block]):
                out[q] = _similar(S[r], train_texts, train_labels, k)
        return out
    return run


def _clean(proba):
    """Probabilità senza NaN/infiniti (il JSON del giro non li ammette)."""
    if proba is None:
        return None
    import numpy as np
    return np.nan_to_num(np.asarray(proba, dtype="float64"), nan=0.0, posinf=1.0, neginf=0.0)


# --- Task 1 -----------------------------------------------------------------------------------

def sentiment_cases(ids: Sequence[str], texts: Sequence[str], final: Sequence[str], classes: Sequence[str],
                    proba, local_pred: Sequence[str] | None, llm_pred: Sequence | None,
                    neighbors: Neighbors | None, p: ReviewParams) -> dict:
    """`proba` (n, k) e `local_pred` del miglior motore locale; `llm_pred` le risposte grezze dell'LLM
    (None = LLM non usato, elemento None = nessuna risposta valida per quel post)."""
    proba = _clean(proba)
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

MIN_THRESHOLD = 0.05            # soglie più basse valgono questo nella banda relativa dei topic


def _rel(r) -> float:
    return abs(r[1] - r[2]) / max(r[2], MIN_THRESHOLD)


def topic_cases(ids: Sequence[str], texts: Sequence[str], final: Sequence[Sequence[str]], labels: Sequence[str],
                thresholds: Sequence[float], proba, local_pred: Sequence | None, llm_pred: Sequence | None, tax,
                neighbors: Neighbors | None, p: ReviewParams) -> dict:
    """`labels`/`thresholds`/`proba` del miglior motore locale (soglia per topic); `final` i topic consegnati.

    In bilico si guarda solo alle due decisioni più fragili del motore locale: il topic scelto più debole
    (min p−t fra i scelti) e l'escluso più forte (max p−t fra gli esclusi); il post è incerto se per una
    delle due r = |p−t| / max(t, MIN_THRESHOLD) ≤ `p.band` (banda relativa alla soglia: con 23 topic e soglie
    basse una banda assoluta segnava tutti i post). Scelti = `local_pred` se c'è, altrimenti p ≥ t.

    Incertezza (0-1, una sola scala): in bilico 1 − r/banda; senza topic 0,9 · max min(p/t, 1); disaccordo
    almeno 0,6; con più motivi il massimo."""
    proba = _clean(proba)
    if len(thresholds) != len(labels):
        raise ValueError(f"topic: {len(labels)} etichette ma {len(thresholds)} soglie")
    if proba is not None and len(ids) and proba.shape[1] != len(labels):
        raise ValueError(f"topic: {len(labels)} etichette ma {proba.shape[1]} colonne di probabilità")
    cases: list[dict] = []
    for i, pid in enumerate(ids):
        rows = ([(lab, float(v), float(t)) for lab, v, t in zip(labels, proba[i], thresholds)]
                if proba is not None and len(labels) else [])
        loc = list(local_pred[i]) if local_pred is not None else None
        picked = set(loc) if loc is not None else {lab for lab, v, t in rows if v >= t}
        sel = min((r for r in rows if r[0] in picked), key=lambda r: r[1] - r[2], default=None)
        exc = max((r for r in rows if r[0] not in picked), key=lambda r: r[1] - r[2], default=None)
        edges = [_rel(r) for r in (sel, exc) if r is not None]
        near = bool(edges) and min(edges) <= p.band
        shaky = {r[0] for r in (sel, exc) if r is not None and _rel(r) <= p.band}
        # l'LLM può omettere i genitori obbligatori: si chiude come i topic consegnati prima di confrontare
        llm = tax.close(llm_pred[i]) if llm_pred is not None and llm_pred[i] is not None else None
        disagree = loc is not None and llm is not None and set(loc) != set(llm)
        no_topic = not final[i]
        if not (near or disagree or no_topic):
            continue
        chosen = set(final[i]) | set(llm or [])
        cands = sorted((r for r in rows if r[1] >= r[2] or _rel(r) <= p.band or r[0] in chosen),
                       key=lambda r: -r[1])[:8]
        cands += [r for r in (sel, exc) if r is not None and r not in cands]
        listed = {r[0] for r in cands}
        cands += [(lab, None, None) for lab in final[i] if lab not in listed]   # es. scelti solo dall'LLM
        inherited: list[str] = []
        for lab in final[i]:
            for anc in tax.required_ancestors(lab):
                if anc in final[i] and anc not in inherited:
                    inherited.append(anc)
        border = (min(1.0, max(0.0, 1.0 - min(edges) / p.band)) if p.band > 0 else 1.0) if near else 0.0
        scores = [border] if near else []
        if no_topic:                                   # vicino a qualche soglia = più incerto
            scores.append(0.9 * max((min(v / t, 1.0) if t > 0 else 1.0 for _, v, t in rows), default=1.0))
        if disagree:
            scores.append(max(border, 0.6))
        unc = max(scores)

        def _dec(r):
            return None if r is None else {"topic": r[0], "probability": _r(r[1]), "threshold": _r(r[2]),
                                           "in_bilico": r[0] in shaky}
        cases.append({
            "index": i, "post_id": pid, "text": str(texts[i])[:TEXT_CHARS], "model": list(final[i]),
            "uncertainty": _r(unc), "disagreement": disagree,
            "reasons": (["vicino alla soglia"] if near else []) + (["disaccordo"] if disagree else [])
                       + (["senza topic"] if no_topic else []),
            "evidence": {"candidates": [{"topic": lab, "probability": _r(v) if v is not None else None,
                                         "threshold": _r(t) if t is not None else None, "in_bilico": lab in shaky}
                                        for lab, v, t in cands],
                         "decisions": {"selected": _dec(sel), "excluded": _dec(exc)},
                         "llm_topics": llm, "inherited": inherited, "rationale": None, "similar": []}})
    res = _finish("topic", p, cases)
    _attach_similar(res["cases"], neighbors)
    return res


# --- Task 3 -----------------------------------------------------------------------------------

def _l2(m):
    """Righe a norma 1 (le righe nulle restano nulle); sparsa resta sparsa."""
    import numpy as np
    if hasattr(m, "toarray"):
        from sklearn.preprocessing import normalize
        return normalize(m, norm="l2", axis=1)
    m = np.asarray(m, dtype="float32")
    return m / np.clip(np.linalg.norm(m, axis=1, keepdims=True), 1e-12, None)


def doc_vectors(texts: Sequence[str], emb=None):
    """Vettori normalizzati dei post: gli embedding del giro se ci sono (densi), altrimenti TF-IDF di caratteri
    (matrice sparsa: mai densa righe × vocabolario, che a 50k post occuperebbe decine di GB)."""
    import numpy as np
    if emb is not None:
        return _l2(np.asarray(emb, dtype="float32"))
    from sklearn.feature_extraction.text import TfidfVectorizer
    return _l2(TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True,
                               dtype=np.float32).fit_transform(list(texts)))


def tm_cases(ids: Sequence[str], texts: Sequence[str], assignments: Sequence[int], words: dict[int, list[str]],
             names: dict[int, str], vectors, p: ReviewParams) -> dict:
    """Casi da rivedere: «outlier» (-1), «appartenenza debole» (similarità al proprio gruppo sotto `p.tm_sim`),
    «caso ambiguo» (un altro gruppo è vicino almeno quanto il proprio) e «gruppo di un solo post» (la similarità non
    è misurabile). In più un campione di controllo di ogni gruppo (`p.tm_quota`, almeno due post), preso fra quelli
    non segnalati: metà i meno vicini, metà a caso, perché un errore può stare anche dove la similarità è alta.
    La similarità al proprio gruppo è calcolata senza il post stesso: altrimenti nei gruppi piccoli
    ogni post somiglia al centro perché ne fa parte. Si usa la similarità e non la probabilità di BERTopic, che il
    giro non calcola per non rallentare."""
    import math
    import random

    import numpy as np
    V = vectors if hasattr(vectors, "toarray") else np.asarray(vectors, dtype="float32")   # sparsa o densa
    topics = sorted(t for t in words if t != -1)            # -1 = outlier, non è un topic
    pos = {t: k for k, t in enumerate(topics)}
    members = {t: [i for i, a in enumerate(assignments) if int(a) == t] for t in topics}
    if topics:
        from scipy import sparse
        # centroidi = media delle righe di ciascun topic, come prodotto con una matrice di appartenenza sparsa:
        # restano sparsi se V lo è; densa è solo S (post × topic)
        r, c, w = [], [], []
        for t in topics:
            for i in members[t]:
                r.append(pos[t]); c.append(i); w.append(1.0)
        M = sparse.csr_matrix((np.asarray(w, dtype="float32"), (r, c)), shape=(len(topics), V.shape[0]))
        T = M @ V                                        # somme, non medie: la direzione è la stessa
        D = V @ T.T
        D = np.asarray(D.toarray() if hasattr(D, "toarray") else D, dtype="float64")
        sq = lambda m: np.asarray((m.multiply(m) if hasattr(m, "multiply") else m * m).sum(axis=1), dtype="float64").ravel()  # noqa: E731
        t2, v2 = sq(T), sq(V)
        S = D / np.clip(np.sqrt(t2), 1e-12, None)
        for t in topics:                                 # v·(T−v) / |T−v|
            for i in members[t]:
                k = pos[t]
                rest = t2[k] - 2 * D[i, k] + v2[i]
                S[i, k] = (D[i, k] - v2[i]) / math.sqrt(rest) if rest > 1e-6 else 0.0
    else:
        S = np.zeros((len(ids), 0), dtype="float32")

    def ref(t: int, i: int) -> dict:
        return {"id": int(t), "name": names.get(t, ""), "keywords": list(words.get(t, [])),
                "similarity": _r(S[i, pos[t]]) if t in pos and members[t] != [i] else None}

    def own_of(i: int) -> float | None:
        a = int(assignments[i])
        return float(S[i, pos[a]]) if a in pos and len(members[a]) > 1 else None

    flagged: dict[int, list[str]] = {}
    for i in range(len(ids)):
        a, own = int(assignments[i]), own_of(i)
        if a == -1:
            flagged[i] = ["outlier"]
        elif own is None:
            flagged[i] = [TM_SINGLE]
        else:
            other = max((float(S[i, pos[t]]) for t in topics if t != a), default=None)
            why = (["appartenenza debole"] if own < p.tm_sim else []) + (
                ["caso ambiguo"] if other is not None and other >= own else [])
            if why:
                flagged[i] = why
    rng, control = random.Random(p.seed), {}
    for t in topics if p.tm_quota > 0 else []:
        free = sorted((i for i in members[t] if i not in flagged), key=lambda j: (S[j, pos[t]], j))
        n = max(2, math.ceil(p.tm_quota * len(members[t])))
        far, rest = free[:(n + 1) // 2], free[(n + 1) // 2:]
        control.update({i: [TM_FAR] for i in far})
        control.update({i: [TM_RANDOM] for i in rng.sample(rest, min(n // 2, len(rest)))})
    cases: list[dict] = []
    for i, reasons in sorted({**flagged, **control}.items()):
        pid, a, own = ids[i], int(assignments[i]), own_of(i)
        order = [topics[k] for k in np.argsort(-S[i], kind="stable")] if topics else []
        proposed = a if a in pos else (order[0] if order else None)
        reps = []
        if proposed is not None:
            best = sorted((j for j in members[proposed] if j != i), key=lambda j: -S[j, pos[proposed]])[:N_SIMILAR]
            reps = [{"post_id": ids[j], "text": str(texts[j])[:SNIPPET_CHARS]} for j in best]
        cases.append({
            "index": i, "post_id": pid, "text": str(texts[i])[:TEXT_CHARS], "model": a,
            "uncertainty": 1.0 if own is None else _r(min(1.0, 1 - own)), "disagreement": False,
            "reasons": reasons,
            "evidence": {"topic": ref(a, i) if a != -1 else {"id": -1, "name": "outlier", "keywords": [],
                                                              "similarity": None},
                         "nearest": [ref(t, i) for t in order if t != a][:2], "representatives": reps}})
    # il limite non deve far sparire il campione di controllo, che ha l'incertezza più bassa
    kept = sorted((c for c in cases if c["index"] in control), key=lambda c: c["index"])
    if len(kept) > MAX_CASES // 4:
        kept = sorted(random.Random(p.seed).sample(kept, MAX_CASES // 4), key=lambda c: c["index"])
    first = _finish("topic_modeling", p, [c for c in cases if c["index"] in flagged])
    return {**first, "found": len(cases), "by_reason": _by_reason(cases),
            "cases": first["cases"][:MAX_CASES - len(kept)] + kept}


# --- motivazioni dell'LLM (task 1 e 2) --------------------------------------------------------

def add_rationales(tasks: dict, llm, timeout: float) -> dict:
    """Riempie `evidence.rationale` dei casi di sentiment e topic. Non solleva mai: lo stato dice com'è andata."""
    cases = [c for t in ("sentiment", "topic") for c in (tasks.get(t) or {}).get("cases", [])]
    if llm is None or not cases or timeout <= 0:
        return {"status": "off", "requested": len(cases) if llm is not None else 0, "received": 0}
    items = [{"i": k, "testo": str(c["text"])[:800],
              "esito": c["model"] if isinstance(c["model"], str) else ", ".join(c["model"]) or "nessun topic"}
             for k, c in enumerate(cases)]
    try:
        got = llm.rationales(items, timeout)
    except Exception:                                  # noqa: BLE001
        got = {}
    for k, c in enumerate(cases):
        if k in got:
            c["evidence"]["rationale"] = got[k]
    n = len(got)
    return {"status": "ok" if n == len(cases) else "partial" if n else "failed",
            "requested": len(cases), "received": n}

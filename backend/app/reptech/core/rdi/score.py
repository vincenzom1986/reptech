"""Punteggio dei file di consegna contro un golden (SOLO prove interne: la Banca il golden non lo dà).

Stesse metriche e stesse tabelle punti dell'All. B.2 usate in validazione incrociata, così il numero
che si legge nella prova generale è confrontabile con quello stimato durante l'addestramento."""
from __future__ import annotations

from pathlib import Path

from app.reptech.core.rdi import dataset as D
from app.reptech.core.rdi import metrics as M
from app.reptech.core.rdi import writer as W
from app.reptech.core.rdi.taxonomy import Taxonomy


def score_outputs(out_dir: str | Path, golden: bytes, golden_name: str, tax: Taxonomy) -> dict:
    from app.reptech.core.rdi.local import sentiment_points, topic_points
    gold = {r.id: r for r in D.load_golden(D.read_table(golden, golden_name), tax).records}
    pred = D.load_golden(D.read_path(Path(out_dir) / W.CLASSIFICATION_FILE), tax,
                         {"id": "id", "text": None, "sentiment": "sentiment", "topic": "topic"}).records
    pairs = [(gold[p.id], p) for p in pred if p.id in gold]
    if not pairs:
        raise ValueError("nessun id del golden corrisponde alle predizioni")
    ms = M.sentiment_metrics([g.sentiment for g, _ in pairs], [p.sentiment for _, p in pairs])
    mt = M.topic_metrics([g.topics for g, _ in pairs], [p.topics for _, p in pairs], tax.names)
    return {"post_confrontati": len(pairs),
            "sentiment": {k: round(v, 2) for k, v in ms.items() if isinstance(v, float)},
            "sentiment_punti": sentiment_points(ms),
            "topic": {k: round(v, 2) for k, v in mt.items() if isinstance(v, float)},
            "topic_punti": topic_points(mt), "topic_punti_ur_letterale": topic_points(mt, "literal")}

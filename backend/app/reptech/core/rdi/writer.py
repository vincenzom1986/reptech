"""I tre CSV di consegna della prova RDI (§6).

UTF-8 senza BOM, separatore `;`, OGNI campo (intestazioni comprese) tra doppi apici, doppi
apici interni raddoppiati, topic multipli e parole chiave separati da `|`, nessun topic = "".
Nessuna riga in più, nessun commento.
"""
from __future__ import annotations

import csv
import io
from pathlib import Path
from typing import Iterable, Sequence

CLASSIFICATION_FILE = "predizioni_classificazione.csv"
ASSIGNMENTS_FILE = "assegnazioni_topic_modeling.csv"
TOPICS_FILE = "descrizione_topic_modeling.csv"

CLASSIFICATION_HEADER = ("id", "sentiment", "topic")
ASSIGNMENTS_HEADER = ("id", "topic_id")
TOPICS_HEADER = ("topic_id", "nome_topic", "parole_chiave")
MAX_KEYWORDS = 10


def to_csv_bytes(header: Sequence[str], rows: Iterable[Sequence]) -> bytes:
    buf = io.StringIO(newline="")
    w = csv.writer(buf, delimiter=";", quotechar='"', quoting=csv.QUOTE_ALL, doublequote=True,
                   lineterminator="\n")
    w.writerow(header)
    for r in rows:
        w.writerow(["" if v is None else str(v) for v in r])
    return buf.getvalue().encode("utf-8")


def classification_rows(ids: Sequence[str], sentiments: Sequence[str],
                        topics: Sequence[Sequence[str]]) -> list[tuple[str, str, str]]:
    if not (len(ids) == len(sentiments) == len(topics)):
        raise ValueError("id, sentiment e topic di lunghezze diverse")
    return [(i, s, "|".join(t)) for i, s, t in zip(ids, sentiments, topics)]


def topics_rows(topics: Sequence[tuple[int, str, Sequence[str]]]) -> list[tuple[str, str, str]]:
    out = []
    for tid, name, words in topics:
        uniq: list[str] = []
        for w in words:
            if w and w not in uniq:
                uniq.append(w)
        out.append((str(int(tid)), name, "|".join(uniq[:MAX_KEYWORDS])))
    return out


def write_all(out_dir: str | Path, *, classification: list | None = None,
              assignments: list | None = None, topics: list | None = None) -> dict[str, Path]:
    """Scrive i file disponibili (ogni task è indipendente: uno che fallisce non blocca gli altri)."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    written: dict[str, Path] = {}
    if classification is not None:
        p = out / CLASSIFICATION_FILE
        p.write_bytes(to_csv_bytes(CLASSIFICATION_HEADER, classification))
        written["classification"] = p
    if assignments is not None:
        p = out / ASSIGNMENTS_FILE
        p.write_bytes(to_csv_bytes(ASSIGNMENTS_HEADER, [(i, str(int(t))) for i, t in assignments]))
        written["assignments"] = p
    if topics is not None:
        p = out / TOPICS_FILE
        p.write_bytes(to_csv_bytes(TOPICS_HEADER, topics_rows(topics)))
        written["topics"] = p
    return written

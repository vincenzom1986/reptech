"""Controlli preliminari del §7, eseguiti sui FILE scritti (byte per byte, come chi valuta).

Ogni problema è un errore bloccante: la consegna non deve partire finché la lista non è vuota.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence

from app.reptech.core.rdi.dataset import SENTIMENT_LABELS
from app.reptech.core.rdi.taxonomy import Taxonomy
from app.reptech.core.rdi.writer import (ASSIGNMENTS_FILE, ASSIGNMENTS_HEADER, CLASSIFICATION_FILE,
                                         CLASSIFICATION_HEADER, MAX_KEYWORDS, TOPICS_FILE, TOPICS_HEADER)

_FIELD = r'"(?:[^"]|"")*"'
_LINE = re.compile(rf"^{_FIELD}(?:;{_FIELD})*$")
_FIELD_RE = re.compile(_FIELD)


@dataclass
class FileCheck:
    name: str
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    stats: dict = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.errors


def _parse(path: Path, header: Sequence[str], chk: FileCheck) -> list[list[str]] | None:
    if not path.exists():
        chk.errors.append("file assente")
        return None
    data = path.read_bytes()
    if data.startswith(b"\xef\xbb\xbf"):
        chk.errors.append("il file inizia con un BOM UTF-8")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        chk.errors.append(f"non è UTF-8 valido ({exc})")
        return None
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines = lines[:-1]
    rows: list[list[str]] = []
    for n, ln in enumerate(lines, 1):
        ln = ln[:-1] if ln.endswith("\r") else ln
        if not _LINE.match(ln):
            chk.errors.append(f"riga {n}: campi non tutti tra doppi apici o separatore diverso da ';'")
            if len(chk.errors) > 20:
                return None
            continue
        rows.append([f[1:-1].replace('""', '"') for f in _FIELD_RE.findall(ln)])
    if not rows:
        chk.errors.append("file vuoto")
        return None
    if rows[0] != list(header):
        chk.errors.append(f"intestazione {rows[0]} diversa da {list(header)}")
    body = rows[1:]
    for n, r in enumerate(body, 2):
        if len(r) != len(header):
            chk.errors.append(f"riga {n}: {len(r)} colonne invece di {len(header)}")
    return [r for r in body if len(r) == len(header)]


def _check_ids(ids: list[str], test_ids: Sequence[str], chk: FileCheck) -> None:
    seen, dup = set(), []
    for i in ids:
        (dup.append(i) if i in seen else seen.add(i))
    if dup:
        chk.errors.append(f"id duplicati: {dup[:10]}{' …' if len(dup) > 10 else ''}")
    expected = set(test_ids)
    missing = [i for i in test_ids if i not in seen]
    extra = [i for i in ids if i not in expected]
    if missing:
        chk.errors.append(f"{len(missing)} id del test mancanti, es. {missing[:5]}")
    if extra:
        chk.errors.append(f"{len(extra)} id non presenti nel test, es. {extra[:5]}")


def check_classification(path: Path, test_ids: Sequence[str], taxonomy: Taxonomy) -> FileCheck:
    chk = FileCheck(CLASSIFICATION_FILE)
    rows = _parse(path, CLASSIFICATION_HEADER, chk)
    if rows is None:
        return chk
    _check_ids([r[0] for r in rows], test_ids, chk)
    dist = {s: 0 for s in SENTIMENT_LABELS}
    n_topics, empty = 0, 0
    for n, (rid, sent, top) in enumerate(rows, 2):
        if sent not in SENTIMENT_LABELS:
            chk.errors.append(f"riga {n} (id {rid}): sentiment non ammesso {sent!r}")
        else:
            dist[sent] += 1
        labels = top.split("|") if top != "" else []
        if any(lab == "" for lab in labels):
            chk.errors.append(f"riga {n} (id {rid}): topic vuoto tra i separatori")
        for v in taxonomy.violations([lab for lab in labels if lab]):
            chk.errors.append(f"riga {n} (id {rid}): {v}")
        n_topics += len(labels)
        empty += not labels
    chk.stats = {"righe": len(rows), "sentiment": dist, "senza_topic": empty,
                 "topic_medi": round(n_topics / len(rows), 2) if rows else 0}
    return chk


def check_topic_modeling(assign_path: Path, topics_path: Path, test_ids: Sequence[str]) -> tuple[FileCheck, FileCheck]:
    a = FileCheck(ASSIGNMENTS_FILE)
    t = FileCheck(TOPICS_FILE)
    arows = _parse(assign_path, ASSIGNMENTS_HEADER, a)
    trows = _parse(topics_path, TOPICS_HEADER, t)
    described: set[int] = set()
    if trows is not None:
        for n, (tid, name, kws) in enumerate(trows, 2):
            if not re.fullmatch(r"\d+", tid):
                t.errors.append(f"riga {n}: topic_id {tid!r} non è un intero non negativo")
                continue
            if int(tid) in described:
                t.errors.append(f"riga {n}: topic_id {tid} descritto due volte")
            described.add(int(tid))
            if not name.strip():
                t.errors.append(f"riga {n}: nome_topic vuoto")
            words = kws.split("|") if kws else []
            if not words or any(not w.strip() for w in words):
                t.errors.append(f"riga {n}: parole_chiave vuote o con termini vuoti")
            if len(set(words)) != len(words):
                t.errors.append(f"riga {n}: parole chiave duplicate")
            if len(words) > MAX_KEYWORDS:
                t.errors.append(f"riga {n}: {len(words)} parole chiave (massimo {MAX_KEYWORDS})")
            elif len(words) < MAX_KEYWORDS:
                t.warnings.append(f"topic {tid}: {len(words)} parole chiave (meno di {MAX_KEYWORDS})")
        t.stats = {"topic_descritti": len(described)}
    if arows is not None:
        _check_ids([r[0] for r in arows], test_ids, a)
        used: dict[int, int] = {}
        for n, (rid, tid) in enumerate(arows, 2):
            if not re.fullmatch(r"-1|\d+", tid):
                a.errors.append(f"riga {n} (id {rid}): topic_id {tid!r} non valido (intero ≥ 0 o -1)")
                continue
            v = int(tid)
            used[v] = used.get(v, 0) + 1
            if v != -1 and trows is not None and v not in described:
                a.errors.append(f"riga {n} (id {rid}): topic_id {v} non descritto in {TOPICS_FILE}")
        unused = sorted(described - set(used))
        if unused:
            t.warnings.append(f"topic descritti ma senza documenti: {unused}")
        a.stats = {"righe": len(arows), "outlier": used.get(-1, 0),
                   "topic_usati": len([k for k in used if k != -1])}
    return a, t


def check_all(out_dir: str | Path, test_ids: Sequence[str], taxonomy: Taxonomy) -> list[FileCheck]:
    out = Path(out_dir)
    a, t = check_topic_modeling(out / ASSIGNMENTS_FILE, out / TOPICS_FILE, test_ids)
    return [check_classification(out / CLASSIFICATION_FILE, test_ids, taxonomy), a, t]

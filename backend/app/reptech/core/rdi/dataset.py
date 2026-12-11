"""Training set e dataset di test della prova RDI: lettura e riconoscimento delle colonne.

Formati: CSV/TXT/TSV (separatore riconosciuto tra `;`, `,`, tab; UTF-8 con o senza BOM, poi
cp1252), Excel (.xlsx), JSON (lista di oggetti o oggetto con una lista).

Regole che non si toccano:
- gli identificativi restano ESATTAMENTE come nel file (stringhe; in Excel i numeri interi
  diventano "12", mai "12.0");
- le anomalie (id duplicati o vuoti, testi vuoti, etichette ignote) si SEGNALANO in `issues`,
  non si correggono in silenzio (§7).
"""
from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.reptech.core.rdi.taxonomy import Taxonomy, norm_key

SENTIMENT_LABELS = ("positivo", "negativo", "neutro")

_SENTIMENT_SYNONYMS = {
    "positivo": "positivo", "positive": "positivo", "pos": "positivo", "+": "positivo", "1": "positivo",
    "molto positivo": "positivo", "fortemente positivo": "positivo", "positiva": "positivo",
    "negativo": "negativo", "negative": "negativo", "neg": "negativo", "-": "negativo", "-1": "negativo",
    "molto negativo": "negativo", "fortemente negativo": "negativo", "negativa": "negativo",
    "neutro": "neutro", "neutral": "neutro", "neutrale": "neutro", "neu": "neutro", "0": "neutro",
    "neutra": "neutro",
}
_EMPTY_TOPICS = {"", "[]", "nessuno", "nessun topic", "none", "null", "nan", "-", '""', "__none__"}

COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "id": ("id", "id_post", "post_id", "identificativo", "codice", "uid", "id post"),
    "text": ("testo", "text", "post", "contenuto", "content", "messaggio", "message", "body", "testo_post"),
    "sentiment": ("sentiment", "sentimento", "polarita", "polarità", "label_sentiment", "etichetta_sentiment"),
    "topic": ("topic", "topics", "temi", "tema", "etichette", "labels", "topic_analysis", "categorie"),
}


class DatasetError(ValueError):
    pass


@dataclass
class Table:
    header: list[str]
    rows: list[dict[str, str]]          # valori sempre stringa ("" per vuoto)
    fmt: str                            # csv / xlsx / json
    delimiter: str | None = None
    encoding: str | None = None


@dataclass
class Record:
    id: str
    text: str
    sentiment: str | None = None
    topics: list[str] | None = None     # None = colonna assente; [] = nessun topic


@dataclass
class Dataset:
    records: list[Record]
    columns: dict[str, str | None]      # ruolo → colonna usata
    table: Table
    issues: list[str] = field(default_factory=list)

    @property
    def ids(self) -> list[str]:
        return [r.id for r in self.records]

    @property
    def texts(self) -> list[str]:
        return [r.text for r in self.records]


# --- lettura grezza ---------------------------------------------------------------------------

def _cell(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return str(v).lower()
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def _decode(data: bytes) -> tuple[str, str]:
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1"), "latin-1"


def _sniff_delimiter(text: str) -> str:
    first = next((ln for ln in text.splitlines() if ln.strip()), "")
    counts = {d: first.count(d) for d in (";", "\t", ",")}
    best = max(counts, key=lambda d: counts[d])
    return best if counts[best] else ";"


def _read_csv(data: bytes) -> Table:
    text, enc = _decode(data)
    delim = _sniff_delimiter(text)
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delim, quotechar='"')
    rows = [r for r in reader]
    rows = [r for r in rows if any(c.strip() for c in r)]
    if not rows:
        raise DatasetError("file vuoto")
    header = [h.strip() for h in rows[0]]
    out = []
    for i, r in enumerate(rows[1:], 2):
        if len(r) > len(header):
            raise DatasetError(f"riga {i}: {len(r)} campi ma l'intestazione ne ha {len(header)} "
                               f"(separatore {delim!r}: controllare i doppi apici)")
        out.append({h: (r[j] if j < len(r) else "") for j, h in enumerate(header)})
    return Table(header, out, "csv", delim, enc)


def _read_xlsx(data: bytes) -> Table:
    from openpyxl import load_workbook
    ws = load_workbook(io.BytesIO(data), read_only=True, data_only=True).worksheets[0]
    rows = [r for r in ws.iter_rows(values_only=True) if r and any(v is not None and str(v).strip() for v in r)]
    if not rows:
        raise DatasetError("foglio vuoto")
    header = [_cell(h).strip() or f"col{j + 1}" for j, h in enumerate(rows[0])]
    return Table(header, [{h: _cell(r[j] if j < len(r) else None) for j, h in enumerate(header)}
                          for r in rows[1:]], "xlsx")


def _read_json(data: bytes) -> Table:
    text, enc = _decode(data)
    raw = json.loads(text)
    if isinstance(raw, dict):
        lists = [v for v in raw.values() if isinstance(v, list)]
        if len(lists) != 1:
            raise DatasetError("JSON: attesa una lista di oggetti")
        raw = lists[0]
    if not isinstance(raw, list) or not all(isinstance(x, dict) for x in raw):
        raise DatasetError("JSON: attesa una lista di oggetti")
    header: list[str] = []
    for obj in raw:
        for k in obj:
            if k not in header:
                header.append(k)
    rows = []
    for obj in raw:
        row = {}
        for h in header:
            v = obj.get(h)
            row[h] = "|".join(_cell(x) for x in v) if isinstance(v, list) else _cell(v)
        rows.append(row)
    return Table(header, rows, "json", None, enc)


def read_table(data: bytes, filename: str = "") -> Table:
    name = filename.lower()
    if data[:4] == b"PK\x03\x04" or name.endswith((".xlsx", ".xlsm")):
        return _read_xlsx(data)
    stripped = data.lstrip(b"\xef\xbb\xbf \r\n\t")
    if name.endswith(".json") or stripped[:1] in (b"[", b"{"):
        try:
            return _read_json(data)
        except (json.JSONDecodeError, DatasetError):
            if name.endswith(".json"):
                raise
    return _read_csv(data)


def read_path(path: str | Path) -> Table:
    p = Path(path)
    return read_table(p.read_bytes(), p.name)


# --- riconoscimento delle colonne -------------------------------------------------------------

def normalize_sentiment(v: Any) -> str | None:
    return _SENTIMENT_SYNONYMS.get(norm_key(v))


def parse_topics(v: Any) -> list[str]:
    """Campo topic grezzo → lista di etichette (separatore `|`, anche lista JSON)."""
    s = "" if v is None else str(v).strip()
    if norm_key(s) in _EMPTY_TOPICS:
        return []
    if s.startswith("["):
        try:
            arr = json.loads(s)
            if isinstance(arr, list):
                return [str(x).strip() for x in arr if str(x).strip()]
        except json.JSONDecodeError:
            pass
    return [p.strip().strip('"').strip() for p in s.split("|") if p.strip().strip('"').strip()]


def _by_alias(header: list[str], role: str) -> str | None:
    keys = {norm_key(h): h for h in header}
    for a in COLUMN_ALIASES[role]:
        if a in keys:
            return keys[a]
    return None


def detect_columns(table: Table, taxonomy: Taxonomy | None = None, *,
                   need: tuple[str, ...] = ("id", "text")) -> dict[str, str | None]:
    """Ruolo → colonna. Prima per nome, poi per contenuto (sul campione delle prime 200 righe)."""
    header, sample = table.header, table.rows[:200]
    cols: dict[str, str | None] = {r: _by_alias(header, r) for r in ("id", "text", "sentiment", "topic")}
    free = [h for h in header if h not in cols.values()]

    def vals(h):
        return [r.get(h, "") for r in sample]

    if cols["sentiment"] is None:
        for h in free:
            v = [x for x in vals(h) if x.strip()]
            if v and sum(normalize_sentiment(x) is not None for x in v) >= 0.9 * len(v):
                cols["sentiment"] = h
                free.remove(h)
                break
    if cols["topic"] is None and taxonomy is not None:
        best, best_score = None, 0.0
        for h in free:
            v = vals(h)
            hits = sum(1 for x in v if any(taxonomy.resolve(t) for t in parse_topics(x)))
            score = hits / len(v) if v else 0
            if score > best_score:
                best, best_score = h, score
        if best is not None and best_score >= 0.2:
            cols["topic"] = best
            free.remove(best)
    if cols["text"] is None and free:
        cols["text"] = max(free, key=lambda h: sum(len(x) for x in vals(h)) / max(1, len(sample)))
        free.remove(cols["text"])
    if cols["id"] is None and free:
        uniq = [h for h in free if len(set(vals(h))) == len(sample) and all(x.strip() for x in vals(h))]
        if uniq:
            cols["id"] = min(uniq, key=lambda h: sum(len(x) for x in vals(h)))
    missing = [r for r in need if not cols.get(r)]
    if missing:
        raise DatasetError(f"colonne non riconosciute: {missing} (intestazione: {header}); "
                           f"indicarle a mano")
    return cols


# --- caricamento ------------------------------------------------------------------------------

def _build(table: Table, cols: dict[str, str | None], taxonomy: Taxonomy | None,
           *, labelled: bool) -> Dataset:
    issues: list[str] = []
    recs: list[Record] = []
    seen: dict[str, int] = {}
    unknown_topics: dict[str, int] = {}
    bad_sent: dict[str, int] = {}
    for i, row in enumerate(table.rows, 2):
        rid = row.get(cols["id"], "")
        if not rid.strip():
            issues.append(f"riga {i}: id vuoto")
        elif rid != rid.strip():
            issues.append(f"riga {i}: id con spazi ai bordi {rid!r} (mantenuto così)")
        if rid in seen:
            issues.append(f"riga {i}: id {rid!r} duplicato (già alla riga {seen[rid]})")
        seen.setdefault(rid, i)
        text = row.get(cols["text"], "") if cols.get("text") else ""
        if cols.get("text") and not text.strip():
            issues.append(f"riga {i}: testo vuoto (id {rid!r})")
        rec = Record(id=rid, text=text)
        if labelled and cols.get("sentiment"):
            raw = row.get(cols["sentiment"], "")
            rec.sentiment = normalize_sentiment(raw)
            if rec.sentiment is None:
                bad_sent[raw] = bad_sent.get(raw, 0) + 1
        if labelled and cols.get("topic"):
            labs = []
            for t in parse_topics(row.get(cols["topic"], "")):
                name = taxonomy.resolve(t) if taxonomy else t
                if name is None:
                    unknown_topics[t] = unknown_topics.get(t, 0) + 1
                elif name not in labs:
                    labs.append(name)
            rec.topics = labs
            if taxonomy is not None:
                for v in taxonomy.violations(labs):
                    if "propagazione" in v or "etichette" in v:
                        issues.append(f"riga {i} (id {rid!r}): {v}")
        recs.append(rec)
    for raw, n in sorted(bad_sent.items(), key=lambda kv: -kv[1]):
        issues.append(f"sentiment non riconosciuto {raw!r} in {n} righe (escluse dall'addestramento del sentiment)")
    for t, n in sorted(unknown_topics.items(), key=lambda kv: -kv[1]):
        issues.append(f"topic non presente nella tassonomia {t!r} in {n} righe (ignorato)")
    return Dataset(recs, cols, table, issues)


def load_training(table: Table, taxonomy: Taxonomy, columns: dict[str, str] | None = None) -> Dataset:
    cols = dict(columns) if columns else detect_columns(table, taxonomy, need=("id", "text"))
    if not cols.get("sentiment") and not cols.get("topic"):
        raise DatasetError("training set: nessuna colonna di sentiment né di topic riconosciuta")
    return _build(table, cols, taxonomy, labelled=True)


def load_golden(table: Table, taxonomy: Taxonomy, columns: dict[str, str] | None = None) -> Dataset:
    """Annotazioni di riferimento (solo per le prove interne): id + etichette, testo facoltativo."""
    cols = dict(columns) if columns else detect_columns(table, taxonomy, need=("id",))
    if cols.get("text") in (cols.get("sentiment"), cols.get("topic")):
        cols["text"] = None
    return _build(table, cols, taxonomy, labelled=True)


def load_test(table: Table, columns: dict[str, str] | None = None) -> Dataset:
    cols = dict(columns) if columns else detect_columns(table, None, need=("id", "text"))
    cols = {"id": cols["id"], "text": cols["text"], "sentiment": None, "topic": None}
    return _build(table, cols, None, labelled=False)


_ID_NUM = re.compile(r"^\d+$")


def id_sort_key(i: str):
    """Ordine stabile per il report (numerico se possibile); i CSV seguono l'ordine del test."""
    return (0, int(i), "") if _ID_NUM.match(i) else (1, 0, i)

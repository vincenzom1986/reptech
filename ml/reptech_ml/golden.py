"""Golden set interno: campione stratificato, fogli di annotazione xlsx, accordo, split.

Simula il "golden dataset" della Banca (RF-IA-MON-OBB-002/004): 2 annotatori indipendenti,
accordo misurato (κ pesato), disaccordi risolti da un esperto, split fisso tune/test.
Il golden NON va mai in git (`golden/` è ignorato) e non deve contenere testi di training.
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.worksheet.datavalidation import DataValidation

from reptech_ml import guidelines as g
from reptech_ml.corpus import CorpusRecord
from reptech_ml.dictionaries import Topic
from reptech_ml.labels import SENTIMENT_CLASSES, normalize_label
from app.reptech.core.tone import TONE_IDS, normalize_tone

NONE_LABEL = "nessuno"
YES_NO = ("sì", "no")
COLUMNS = ("uid", "fonte", "testo", "sentiment", "topic_primario", "topic_secondari",
           "interlocuzione", "note", "tono")
_BASE = 8                     # colonne obbligatorie: i fogli senza "tono" (campagne precedenti) restano validi
_EXTREMES = ("fortemente negativo", "fortemente positivo")


class AnnotationError(ValueError):
    pass


@dataclass
class Annotation:
    uid: str
    sentiment: str
    topic: str                  # id topic o NONE_LABEL
    secondary: tuple[str, ...]
    interlocution: bool | None  # None per le news
    note: str = ""
    tone: str | None = None     # id tono (solo post, facoltativo: RF-SOCIAL-QUAL-001)


@dataclass
class GoldItem:
    uid: str
    source_type: str
    text: str
    sentiment: str
    topic: str
    interlocution: bool | None
    tone: str | None = None


# --- campionamento -------------------------------------------------------------------------

def sample_golden(records: list[CorpusRecord], distilled: dict[str, str], n: int = 1500, *,
                  post_share: float = 0.6, extreme_min_share: float = 0.12,
                  exclude_uids: set[str] = frozenset(), seed: int = 7) -> list[CorpusRecord]:
    """`distilled`: uid → classe di sentiment distillata (per stratificare).

    Quota post/news fissa; le classi estreme hanno almeno `extreme_min_share` ciascuna se ci sono
    abbastanza candidati; gli uid di training (`exclude_uids`) non entrano mai (niente contaminazione).
    """
    rng = random.Random(seed)
    pool = sorted((r for r in records if r.uid not in exclude_uids and r.uid in distilled),
                  key=lambda r: r.uid)
    chosen: list[CorpusRecord] = []
    for src, share in (("post", post_share), ("news", 1 - post_share)):
        target = round(n * share)
        cands = [r for r in pool if r.source_type == src]
        by_cls = {c: [r for r in cands if distilled[r.uid] == c] for c in SENTIMENT_CLASSES}
        for lst in by_cls.values():
            rng.shuffle(lst)
        picked: list[CorpusRecord] = []
        for c in _EXTREMES:
            picked += by_cls[c][:round(target * extreme_min_share)]
        taken = {r.uid for r in picked}
        rest = [r for r in cands if r.uid not in taken]
        rng.shuffle(rest)
        picked += rest[:max(0, target - len(picked))]
        chosen += picked
    return sorted(chosen, key=lambda r: r.uid)


# --- fogli di annotazione ------------------------------------------------------------------

def write_annotation_sheet(records: list[CorpusRecord], topics: list[Topic], path: str | Path,
                           annotator: str) -> None:
    """Foglio per un annotatore: testo mascherato, menu a tendina, righe mescolate con un
    seed che dipende dall'annotatore (niente effetti d'ordine condivisi)."""
    rows = list(records)
    random.Random(f"order-{annotator}").shuffle(rows)
    wb = Workbook()
    ws = wb.active
    ws.title = "Annotazione"
    ws.append(COLUMNS)
    for r in rows:
        ws.append([r.uid, r.source_type, r.text_masked, None, None, None, None, None, None])
    last = len(rows) + 1

    lists = wb.create_sheet("Liste")
    topic_ids = [t.id for t in topics] + [NONE_LABEL]
    for i, v in enumerate(SENTIMENT_CLASSES, 1):
        lists.cell(row=i, column=1, value=v)
    for i, v in enumerate(topic_ids, 1):
        lists.cell(row=i, column=2, value=v)
    for i, v in enumerate(YES_NO, 1):
        lists.cell(row=i, column=3, value=v)
    for i, v in enumerate(TONE_IDS, 1):
        lists.cell(row=i, column=4, value=v)
    lists.sheet_state = "hidden"
    for col, ref in (("D", f"Liste!$A$1:$A${len(SENTIMENT_CLASSES)}"),
                     ("E", f"Liste!$B$1:$B${len(topic_ids)}"),
                     ("G", f"Liste!$C$1:$C${len(YES_NO)}"),
                     ("I", f"Liste!$D$1:$D${len(TONE_IDS)}")):
        dv = DataValidation(type="list", formula1=ref, allow_blank=True, showErrorMessage=True)
        ws.add_data_validation(dv)
        dv.add(f"{col}2:{col}{last}")
    ws.column_dimensions["C"].width = 90
    ws.freeze_panes = "D2"

    guide = wb.create_sheet("Linee guida")
    for line in g.render_markdown().splitlines():
        guide.append([line])
    guide.column_dimensions["A"].width = 140
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)


def read_annotation_sheet(path: str | Path, topics: list[Topic]) -> dict[str, Annotation]:
    """Legge e valida un foglio compilato. Solleva AnnotationError con l'elenco delle righe
    incomplete o con valori non ammessi (da correggere prima di calcolare l'accordo)."""
    ws = load_workbook(path, read_only=True)["Annotazione"]
    it = ws.iter_rows(values_only=True)
    header = tuple(next(it))
    if header[:_BASE] != COLUMNS[:_BASE]:
        raise AnnotationError(f"intestazione inattesa: {header}")
    has_tone = len(header) > _BASE and header[_BASE] == "tono"
    known = {t.id for t in topics} | {NONE_LABEL}
    out, errors = {}, []
    for n, row in enumerate(it, 2):
        uid, src, _, sent, topic, secondary, inter, note, tone_raw = (list(row) + [None] * 9)[:9]
        if not uid:
            continue
        try:
            s = normalize_label(str(sent or ""))
        except ValueError:
            errors.append(f"riga {n}: sentiment mancante o non valido ({sent!r})")
            continue
        t = str(topic or "").strip()
        if t not in known:
            errors.append(f"riga {n}: topic primario mancante o sconosciuto ({topic!r})")
            continue
        sec = tuple(x for x in (y.strip() for y in str(secondary or "").split(",")) if x)
        bad = [x for x in sec if x not in known or x == NONE_LABEL]
        if bad:
            errors.append(f"riga {n}: topic secondari sconosciuti {bad}")
            continue
        iv = str(inter or "").strip().lower()
        if src == "post" and iv not in YES_NO:
            errors.append(f"riga {n}: interlocuzione mancante (sì/no)")
            continue
        tone = None
        if has_tone and src == "post" and tone_raw not in (None, ""):
            tone = normalize_tone(tone_raw)
            if tone is None:
                errors.append(f"riga {n}: tono sconosciuto ({tone_raw!r}); ammessi: {', '.join(TONE_IDS)}")
                continue
        out[str(uid)] = Annotation(str(uid), s, t, sec,
                                   (iv == "sì") if src == "post" else None, str(note or ""), tone)
    if errors:
        raise AnnotationError(f"{path}: {len(errors)} righe da correggere\n" + "\n".join(errors[:50]))
    return out


# --- accordo -------------------------------------------------------------------------------

def cohen_kappa(a: list, b: list, categories: list, *, weights: str | None = None) -> float:
    """κ di Cohen; `weights="quadratic"` per scale ordinali (sentiment)."""
    if len(a) != len(b) or not a:
        raise ValueError("servono due liste non vuote della stessa lunghezza")
    k = len(categories)
    idx = {c: i for i, c in enumerate(categories)}
    obs = [[0.0] * k for _ in range(k)]
    for x, y in zip(a, b):
        obs[idx[x]][idx[y]] += 1
    n = len(a)
    ra = [sum(row) for row in obs]
    rb = [sum(obs[i][j] for i in range(k)) for j in range(k)]

    def w(i, j):
        if weights == "quadratic":
            return (i - j) ** 2 / (k - 1) ** 2 if k > 1 else 0.0
        return 0.0 if i == j else 1.0

    num = sum(w(i, j) * obs[i][j] for i in range(k) for j in range(k)) / n
    den = sum(w(i, j) * ra[i] * rb[j] for i in range(k) for j in range(k)) / (n * n)
    return 1.0 - num / den if den else 1.0


def agreement(a: dict[str, Annotation], b: dict[str, Annotation]) -> dict:
    uids = sorted(set(a) & set(b))
    if not uids:
        raise ValueError("nessun uid in comune tra i due annotatori")
    sa = [a[u].sentiment for u in uids]
    sb = [b[u].sentiment for u in uids]
    topics = sorted({a[u].topic for u in uids} | {b[u].topic for u in uids})
    pi = [u for u in uids if a[u].interlocution is not None and b[u].interlocution is not None]
    confusion = {x: {y: 0 for y in SENTIMENT_CLASSES} for x in SENTIMENT_CLASSES}
    for x, y in zip(sa, sb):
        confusion[x][y] += 1
    cls = list(SENTIMENT_CLASSES)
    return {
        "n": len(uids),
        "sentiment_exact": 100.0 * sum(x == y for x, y in zip(sa, sb)) / len(uids),
        "sentiment_within_1": 100.0 * sum(abs(cls.index(x) - cls.index(y)) <= 1 for x, y in zip(sa, sb)) / len(uids),
        "sentiment_kappa_quadratic": cohen_kappa(sa, sb, cls, weights="quadratic"),
        "topic_kappa": cohen_kappa([a[u].topic for u in uids], [b[u].topic for u in uids], topics),
        "interlocution_kappa": (cohen_kappa([a[u].interlocution for u in pi],
                                            [b[u].interlocution for u in pi], [True, False]) if pi else None),
        **_tone_agreement(a, b, uids),
        "confusion": confusion,
    }


def _tone_agreement(a, b, uids) -> dict:
    """Accordo sul tono sulle righe annotate da entrambi (il tono è facoltativo)."""
    both = [u for u in uids if a[u].tone and b[u].tone]
    if not both:
        return {"tone_n": 0, "tone_exact": None, "tone_kappa": None}
    ta, tb = [a[u].tone for u in both], [b[u].tone for u in both]
    cats = [t for t in TONE_IDS if t in set(ta) | set(tb)]
    return {"tone_n": len(both), "tone_exact": 100.0 * sum(x == y for x, y in zip(ta, tb)) / len(both),
            "tone_kappa": cohen_kappa(ta, tb, cats)}


def disagreements(a: dict[str, Annotation], b: dict[str, Annotation]) -> list[str]:
    return [u for u in sorted(set(a) & set(b))
            if a[u].sentiment != b[u].sentiment or a[u].topic != b[u].topic
            or a[u].interlocution != b[u].interlocution
            or (a[u].tone and b[u].tone and a[u].tone != b[u].tone)]


def adjudication_sheet(a, b, records: dict[str, CorpusRecord], topics: list[Topic],
                       path: str | Path) -> int:
    """Foglio per l'esperto: solo i disaccordi, con le due proposte a confronto. Stesse colonne
    del foglio di annotazione (+ proposte A/B) → si rilegge con `read_annotation_sheet`."""
    uids = disagreements(a, b)
    write_annotation_sheet([records[u] for u in uids], topics, path, "adjudicator")
    wb = load_workbook(path)
    ws = wb["Annotazione"]
    ws.cell(row=1, column=10, value="proposta_A")
    ws.cell(row=1, column=11, value="proposta_B")
    for row in range(2, ws.max_row + 1):
        u = ws.cell(row=row, column=1).value
        for col, ann in ((10, a[u]), (11, b[u])):
            ws.cell(row=row, column=col,
                    value=f"{ann.sentiment} | {ann.topic} | {ann.interlocution} | {ann.tone or '-'}")
    wb.save(path)
    return len(uids)


# --- finalizzazione ------------------------------------------------------------------------

def finalize(a, b, adjudicated: dict[str, Annotation], records: dict[str, CorpusRecord], *,
             tune_size: int = 1000, seed: int = 7) -> tuple[list[GoldItem], list[GoldItem]]:
    """Gold = accordo pieno A/B oppure decisione dell'esperto. Split tune/test stratificato per
    (fonte, classe), deterministico e senza sovrapposizione."""
    final: dict[str, Annotation] = {}
    for u in sorted(set(a) & set(b)):
        if u in adjudicated:
            final[u] = adjudicated[u]
        elif u not in disagreements({u: a[u]}, {u: b[u]}):
            final[u] = a[u]
    items = [GoldItem(u, records[u].source_type, records[u].text_masked, x.sentiment, x.topic,
                      x.interlocution, x.tone) for u, x in sorted(final.items())]
    rng = random.Random(seed)
    strata: dict[tuple, list[GoldItem]] = {}
    for it in items:
        strata.setdefault((it.source_type, it.sentiment), []).append(it)
    ratio = min(1.0, tune_size / len(items)) if items else 0.0
    tune, test = [], []
    for key in sorted(strata):
        lst = strata[key]
        rng.shuffle(lst)
        cut = round(len(lst) * ratio)
        tune += lst[:cut]
        test += lst[cut:]
    return sorted(tune, key=lambda x: x.uid), sorted(test, key=lambda x: x.uid)


def write_gold(items: list[GoldItem], path: str | Path) -> None:
    """Formato harness (Task 11): prima colonna testo, poi colonne gold."""
    wb = Workbook()
    ws = wb.active
    ws.title = "gold"
    ws.append(["testo", "uid", "fonte", "sentiment_atteso", "topic_atteso", "interlocuzione_attesa", "tono_atteso"])
    for it in items:
        ws.append([it.text, it.uid, it.source_type, it.sentiment,
                   "__none__" if it.topic == NONE_LABEL else it.topic,
                   None if it.interlocution is None else ("sì" if it.interlocution else "no"), it.tone])
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)

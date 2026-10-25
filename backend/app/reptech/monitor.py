"""Monitoraggio modelli RepTech (RF-IA-MON-OBB-001…004, RF-IA-MOD-QUAL-001).

- `analyze`: playground — per ogni testo ente target, testo mascherato, sentiment con motivazione,
  interlocuzione, ambito di tutela con le parole chiave che lo hanno determinato, topic generale più
  affine. Stessa catena della produzione (dizionario in vigore oggi, mascheramento, prompt).
- `batch_workbook`: Excel in → stesso Excel con le colonne dei risultati.
- `evaluate_workbook`: Excel con golden → metriche della RDI (precision/recall sui negativi,
  macro-F1, misclassification/unclassified) e punti delle tabelle B.2.
- `bias_workbook`: sostituzione del nome dell'ente target con altri enti del dizionario, con e senza
  mascheramento → effetto del nome sul sentiment.
"""
from __future__ import annotations

import io
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.ai.errors import AiUnavailableError
from app.reptech.core import metrics as M
from app.reptech.core import tone as tn
from app.reptech.core import points as P
from app.reptech.core.entities import EntityMatcher, target_of
from app.reptech.core.labels import CLASS_VALUES, SENTIMENT_CLASSES, coherent_score, normalize_label
from app.reptech.core.llm_labeler import LabelItem
from app.reptech.core.sources import NEWS_CHANNELS
from app.reptech.core.topics_rules import NONE_TOPIC

ANALYSES = ("all", "sentiment", "topic", "interlocution", "tone")
MAX_BATCH = 1000               # righe per file (playground/valutazione/bias)
MAX_BIAS_SUBSTITUTES = 5
_WORD_RE = re.compile(r"[^\W\d_]{3,}", re.UNICODE)


class InputError(ValueError):
    """File o parametri non validi: messaggio pensato per l'utente."""


@dataclass
class Context:
    """Dizionari in vigore oggi + topic generali attivi: tutto ciò che serve per analizzare un testo."""
    matcher: EntityMatcher | None
    entities: dict[str, dict]
    handles: dict[str, str]
    rules: object | None
    topic_names: dict[str, str]
    general: dict[str, dict[int, dict]] = field(default_factory=dict)
    topics: list = field(default_factory=list)


def load_context(db: Session, project_id: int) -> Context:
    from app.reptech.classifier import _TopicVersions
    from app.reptech.enrich import _Versions
    from app.reptech.topic_model import general_topics
    today = datetime.now(timezone.utc).date()
    up, matcher, handles = _Versions(db, project_id).for_date(today)
    ents = {}
    if up is not None:
        from app.reptech.dictionaries_store import entities_of
        ents = {e.id: {"key": e.id, "name": e.name, "handles": [h for hs in e.accounts.values() for h in hs]}
                for e in entities_of(db, up)}
    _, topics, rules = _TopicVersions(db, project_id).for_date(today)
    return Context(matcher, ents, handles or {}, rules, {t.id: t.name for t in topics},
                   general_topics(db, project_id), list(topics))


def resolve_target(ctx: Context, value: str | None) -> str | None:
    """Ente indicato dall'utente: chiave, nome (anche parziale) o account (@handle)."""
    v = (value or "").strip()
    if not v:
        return None
    low = v.lstrip("@").lower()
    if low in ctx.handles:
        return ctx.handles[low]
    for k, e in ctx.entities.items():
        if low == k.lower() or low == e["name"].lower():
            return k
    for k, e in ctx.entities.items():
        if low in e["name"].lower():
            return k
    return None


def source_type_from(value: str | None) -> str:
    v = (value or "").strip().lower()
    return "news" if v in NEWS_CHANNELS or v in ("articolo", "articoli", "news") else "post"


def _general_affinity(ctx: Context, scope: str, text: str) -> dict | None:
    """Topic generale più affine: più parole del cluster presenti nel testo (almeno 2). Il modello
    non supervisionato gira sul worker; qui si usa la sua descrizione (parole c-TF-IDF)."""
    tokens = {w.lower() for w in _WORD_RE.findall(text)}
    best = None
    for tid, t in (ctx.general.get(scope) or {}).items():
        hits = [w for w in t.get("keywords", []) if w in tokens]
        if len(hits) >= 2 and (best is None or len(hits) > len(best[2])):
            best = (tid, t.get("label"), hits)
    return {"id": best[0], "label": best[1], "matched": best[2]} if best else None


def batch_size_of(classifier) -> int:
    return getattr(classifier, "batch_size", 20) or 20


def masked_batches(keys: list[tuple[str, str]], size: int):
    """(offset, batch di LabelItem) sui testi distinti: ciò che va al classificatore, chiamata per
    chiamata. Stessa suddivisione per la classificazione vera e per la stima del costo."""
    for i in range(0, len(keys), size):
        chunk = keys[i:i + size]
        yield i, [LabelItem(str(i + j), st, text) for j, (st, text) in enumerate(chunk)]


def distinct_items(items: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Testi distinti nell'ordine di prima comparsa (la cache di `classify_masked`)."""
    return list(dict.fromkeys(items))


def classify_masked(db: Session, classifier, items: list[tuple[str, str]], topics, org_id) -> list:
    """(source_type, testo mascherato) → Label|None, a lotti, con cache sui testi identici."""
    keys = distinct_items(items)
    uniq = {k: i for i, k in enumerate(keys)}
    out: list = [None] * len(keys)
    for i, batch in masked_batches(keys, batch_size_of(classifier)):
        try:
            labels = classifier.classify(batch, topics, db=db, org_id=org_id)
        except AiUnavailableError:
            raise                      # AI spenta a metà: 409 chiaro, non risultati «mancanti»
        except Exception:  # noqa: BLE001 — errore del provider: risultato mancante, non un 500
            labels = [None] * len(batch)
        for j, lbl in enumerate(labels):
            out[i + j] = lbl
    return [out[uniq[it]] for it in items]


def check_analysis(analysis: str) -> None:
    if analysis not in ANALYSES:
        raise InputError(f"analisi deve essere una di {list(ANALYSES)}")


def prepare_rows(ctx: Context, rows: list[dict], *, masked: bool = True) -> list[tuple]:
    """(testo, fonte, ente target, hit, testo mascherato) per ogni riga: il testo mascherato è ciò
    che va all'LLM. Stessa preparazione per l'analisi vera e per la stima del costo."""
    prepared = []
    for r in rows:
        text = str(r.get("text") or "")
        hits = ctx.matcher.match(text) if ctx.matcher else []
        explicit_target = resolve_target(ctx, r.get("target"))
        hit = next((h for h in hits if h.entity_id == explicit_target), None) if explicit_target else target_of(hits)
        target = explicit_target or (hit.entity_id if hit else None)
        m_text = ctx.matcher.mask(text, target) if (ctx.matcher and masked) else text
        prepared.append((text, source_type_from(r.get("source")), target, hit, m_text))
    return prepared


def analyze(db: Session, project_id: int, rows: list[dict], classifier, *, analysis: str = "all",
            org_id: int | None = None, ctx: Context | None = None, masked: bool = True) -> list[dict]:
    """rows = [{text, target?, source?}] → risultati spiegati, nello stesso ordine."""
    check_analysis(analysis)
    ctx = ctx or load_context(db, project_id)
    prepared = prepare_rows(ctx, rows, masked=masked)
    labels = [None] * len(prepared)
    if analysis != "topic" and classifier is not None:
        labels = classify_masked(db, classifier, [(st, mt) for _, st, _, _, mt in prepared], ctx.topics, org_id)
    out = []
    for (text, st, target, hit, m_text), lbl in zip(prepared, labels):
        res = {"text": text, "source_type": st, "entity": target,
               "entity_name": ctx.entities.get(target, {}).get("name") if target else None,
               "mention_kind": hit.kind if hit else None, "masked_text": m_text,
               "model": getattr(classifier, "version", None) if analysis != "topic" else None}
        tone = None
        if analysis in ("all", "sentiment", "interlocution", "tone"):
            ok = lbl is not None and lbl.sentiment in SENTIMENT_CLASSES
            refined_from = None
            if ok:
                from app.reptech.classifier import refine_with_tone
                lbl, tone, refined_from = refine_with_tone(lbl, m_text, st, getattr(classifier, "version", None))
            elif analysis == "tone":
                tone = tn.tone_for(None, m_text, st)
            res.update({
                "tone": tone.tone if tone else None,
                "tone_label": tn.TONES[tone.tone]["label"] if tone else None,
                "tone_confidence": tone.confidence if tone else None,
                "tone_evidence": list(tone.evidence) if tone else [],
                "tone_source": tone.source if tone else None,
                "sentiment_refined_from": refined_from,
            })
        if analysis == "tone":
            out.append(res)
            continue
        if analysis in ("all", "sentiment", "interlocution"):
            res.update({
                "sentiment_class": lbl.sentiment if ok else None,
                "sentiment_score": coherent_score(lbl.sentiment, CLASS_VALUES[SENTIMENT_CLASSES.index(lbl.sentiment)], st) if ok else None,
                "rationale": lbl.rationale if ok else None,
                "interlocution": (bool(lbl.interlocution) if st == "post" else None) if ok else None,
                "error": None if ok else "classificazione non riuscita (riprovare o cambiare modello)",
            })
        if analysis in ("all", "topic"):
            primary, conf, evidence = ctx.rules.classify(m_text) if ctx.rules else (NONE_TOPIC, 0.0, [])
            res.update({
                "topic": None if primary == NONE_TOPIC else primary,
                "topic_name": ctx.topic_names.get(primary) if primary != NONE_TOPIC else None,
                "topic_confidence": round(conf, 2), "topic_evidence": evidence,
                "topics": ctx.rules.all_topics(m_text) if ctx.rules else [],
                "general_topic": _general_affinity(ctx, st, m_text),
            })
        out.append(res)
    return out


# --- Excel ------------------------------------------------------------------------------------

_TARGET_HEADERS = ("ente", "intermediario", "target", "account", "ente target", "entity")
_SOURCE_HEADERS = ("fonte", "tipo", "source", "tipo fonte", "source_type", "canale", "channel")
_GOLD_SENT_HEADERS = ("sentiment", "giudizio", "gold_sentiment", "sentiment atteso", "classe", "gold")
_GOLD_TOPIC_HEADERS = ("topic", "gold_topic", "topic atteso", "ambito")
_GOLD_TONE_HEADERS = ("tono", "tone", "gold_tone", "tono atteso", "tono_atteso")


def _norm_header(h) -> str:
    return " ".join(str(h or "").strip().lower().replace("_", " ").split())


def read_workbook(content: bytes):
    """(workbook, foglio, intestazioni, righe) — prima riga = intestazioni, prima colonna = testo."""
    from openpyxl import load_workbook
    try:
        wb = load_workbook(io.BytesIO(content))
    except Exception as exc:  # noqa: BLE001
        raise InputError("Il file deve essere un Excel .xlsx valido") from exc
    ws = wb.worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        raise InputError("Il file è vuoto")
    headers = [_norm_header(h) for h in rows[0]]
    data = [r for r in rows[1:] if r and r[0] not in (None, "")]
    if not data:
        raise InputError("Nessun testo nella prima colonna")
    if len(data) > MAX_BATCH:
        raise InputError(f"Al massimo {MAX_BATCH} righe per file")
    return wb, ws, headers, data


def _col(headers: list[str], names: tuple[str, ...]) -> int | None:
    for i, h in enumerate(headers):
        if i > 0 and (h in names or h.replace(" ", "_") in names):
            return i
    return None


def _rows_from(headers, data) -> list[dict]:
    ti, si = _col(headers, _TARGET_HEADERS), _col(headers, _SOURCE_HEADERS)
    return [{"text": r[0], "target": r[ti] if ti is not None and ti < len(r) else None,
             "source": r[si] if si is not None and si < len(r) else None} for r in data]


RESULT_COLUMNS = {
    "sentiment": [("sentiment_giudizio", "sentiment_class"), ("sentiment_score", "sentiment_score"),
                  ("motivazione", "rationale")],
    "interlocution": [("interlocuzione", "interlocution"), ("motivazione", "rationale")],
    "topic": [("topic", "topic_name"), ("topic_parole_chiave", "topic_evidence"),
              ("topic_generale", "general_topic")],
}
RESULT_COLUMNS["tone"] = [("tono", "tone_label"), ("tono_confidenza", "tone_confidence"),
                          ("tono_evidenze", "tone_evidence"), ("tono_fonte", "tone_source")]
RESULT_COLUMNS["sentiment"] = RESULT_COLUMNS["sentiment"] + [("sentiment_prima_del_tono", "sentiment_refined_from")]
RESULT_COLUMNS["all"] = ([("ente_target", "entity_name")] + RESULT_COLUMNS["sentiment"]
                         + [("interlocuzione", "interlocution")] + RESULT_COLUMNS["topic"]
                         + RESULT_COLUMNS["tone"] + [("modello", "model")])


def _cell(v):
    if isinstance(v, dict):
        return v.get("label")
    if isinstance(v, (list, tuple)):
        return ", ".join(str(x) for x in v)
    if isinstance(v, bool):
        return "sì" if v else "no"
    return v


def _save(wb) -> bytes:
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def batch_workbook(db, project_id, content: bytes, classifier, *, analysis="all", org_id=None) -> tuple[bytes, int]:
    """Stesso file con le colonne dei risultati accodate (RF-IA-MON-OBB-001, istanze multiple)."""
    wb, ws, headers, data = read_workbook(content)
    results = analyze(db, project_id, _rows_from(headers, data), classifier, analysis=analysis, org_id=org_id)
    cols = RESULT_COLUMNS[analysis]
    start = len(headers) + 1
    for j, (name, _) in enumerate(cols):
        ws.cell(row=1, column=start + j, value=name)
    # le righe con testo vuoto sono state saltate: si riscrive riga per riga del foglio originale
    it = iter(results)
    for i, row in enumerate(ws.iter_rows(min_row=2), start=2):
        if row[0].value in (None, ""):
            continue
        res = next(it)
        for j, (_, key) in enumerate(cols):
            ws.cell(row=i, column=start + j, value=_cell(res.get(key)))
    return _save(wb), len(results)


# --- valutazione con golden (RF-IA-MON-OBB-002/004) --------------------------------------------

def _gold_sentiment(v) -> str | None:
    if v in (None, ""):
        return None
    try:
        return normalize_label(str(v))
    except ValueError as exc:
        raise InputError(f"Valore di sentiment non riconosciuto nel golden: {v!r}") from exc


def _gold_topic(v, names: dict[str, str]) -> str | None:
    s = str(v or "").strip()
    if not s:
        return None
    if s.lower() in ("nessuno", "nessun topic", "none", "__none__", "altro"):
        return NONE_TOPIC
    by_name = {n.lower(): k for k, n in names.items()}
    return s if s in names else by_name.get(s.lower(), s)


def _gold_tone(v) -> str | None:
    if v in (None, ""):
        return None
    t = tn.normalize_tone(v)
    if t is None:
        raise InputError(f"Valore di tono non riconosciuto nel golden: {v!r} (ammessi: {', '.join(tn.TONE_IDS)})")
    return t


def evaluate(results: list[dict], gold_sent: list, gold_topic: list, gold_tone: list | None = None) -> dict:
    """Metriche e punti RDI sulle righe che hanno il valore atteso."""
    out: dict = {}
    if gold_tone and any(gold_tone):
        out["tone"] = tn.evaluate_tone(gold_tone, [r.get("tone") for r in results],
                                       [r.get("tone_confidence") for r in results])
    pairs = [(g, r.get("sentiment_class")) for g, r in zip(gold_sent, results) if g]
    if pairs:
        yt = [g for g, _ in pairs]
        yp = [p or "neutro" for _, p in pairs]         # predizione mancante = errore (conta come neutro)
        prec, rec = M.negative_precision_recall(yt, yp)
        f1 = M.macro_f1(yt, yp)
        pts = {"neg_precision": P.points_precision(prec), "neg_recall": P.points_recall(rec),
               "macro_f1": P.points_f1(f1)}
        conf = Counter(zip(yt, yp))
        out["sentiment"] = {
            "n": len(pairs), "missing": sum(1 for _, p in pairs if not p),
            "neg_precision": round(prec, 1), "neg_recall": round(rec, 1), "macro_f1": round(f1, 1),
            "points": pts, "requirement_points": round(P.requirement_points(*pts.values()), 2),
            "confusion": [{"gold": g, "pred": p, "n": conf.get((g, p), 0)}
                          for g in SENTIMENT_CLASSES for p in SENTIMENT_CLASSES if conf.get((g, p))],
        }
        # contributo del tono alla sentiment analysis: stesse righe, sentiment PRIMA dell'affinamento
        raw = [(g, r.get("sentiment_refined_from") or r.get("sentiment_class") or "neutro")
               for g, r in zip(gold_sent, results) if g]
        changed = sum(1 for g, r in zip(gold_sent, results) if g and r.get("sentiment_refined_from"))
        f1_raw = M.macro_f1([g for g, _ in raw], [p for _, p in raw])
        p_raw, r_raw = M.negative_precision_recall([g for g, _ in raw], [p for _, p in raw])
        out["tone_refinement"] = {
            "changed": changed, "macro_f1_without_tone": round(f1_raw, 1), "macro_f1_with_tone": round(f1, 1),
            "delta_macro_f1": round(f1 - f1_raw, 1), "neg_recall_without_tone": round(r_raw, 1),
            "neg_recall_with_tone": round(rec, 1), "neg_precision_without_tone": round(p_raw, 1),
            "neg_precision_with_tone": round(prec, 1)}
    tpairs = [(g, r.get("topic")) for g, r in zip(gold_topic, results) if g]
    if tpairs:
        rates = M.topic_rates([g for g, _ in tpairs], [p for _, p in tpairs])
        pts = {"misclassification": P.points_misclassification(rates["misclassification"]),
               "unclassified": P.points_unclassified(rates["unclassified"])}
        out["topic"] = {"n": rates["n"], "misclassification": round(rates["misclassification"], 1),
                        "unclassified": round(rates["unclassified"], 1), "accuracy": round(rates["accuracy"], 1),
                        "points": pts, "requirement_points": round(P.requirement_points(*pts.values()), 2)}
    return out


def evaluate_workbook(db, project_id, content: bytes, classifier, *, org_id=None) -> tuple[bytes, dict]:
    from openpyxl import Workbook
    _, _, headers, data = read_workbook(content)
    gs, gt = _col(headers, _GOLD_SENT_HEADERS), _col(headers, _GOLD_TOPIC_HEADERS)
    gn = _col(headers, _GOLD_TONE_HEADERS)
    if gs is None and gt is None and gn is None:
        raise InputError("Serve almeno una colonna con i valori attesi: 'sentiment', 'topic' e/o 'tono'")
    ctx = load_context(db, project_id)
    # sentiment o tono attesi → stessa catena della produzione (modello scelto + tono + affinamento)
    analysis = "all" if gs is not None or gn is not None else "topic"
    results = analyze(db, project_id, _rows_from(headers, data), classifier, analysis=analysis, org_id=org_id, ctx=ctx)
    gold_sent = [_gold_sentiment(r[gs]) if gs is not None and gs < len(r) else None for r in data]
    gold_topic = [_gold_topic(r[gt], ctx.topic_names) if gt is not None and gt < len(r) else None for r in data]
    gold_tone = [_gold_tone(r[gn]) if gn is not None and gn < len(r) else None for r in data]
    summary = evaluate(results, gold_sent, gold_topic, gold_tone)
    summary["model"] = getattr(classifier, "version", None) if analysis == "all" else None
    summary["rows"] = len(data)
    wb = Workbook()
    ws = wb.active
    ws.title = "Risultati"
    ws.append(["testo", "sentiment atteso", "sentiment previsto", "score", "corretto", "topic atteso",
               "topic previsto", "parole chiave", "motivazione", "tono atteso", "tono previsto",
               "tono confidenza", "tono evidenze", "sentiment prima del tono"])
    for r, g, t, gt_ in zip(results, gold_sent, gold_topic, gold_tone):
        ws.append([r["text"], g, r.get("sentiment_class"), r.get("sentiment_score"),
                   None if not g else ("sì" if g == r.get("sentiment_class") else "no"), t,
                   r.get("topic") or (NONE_TOPIC if t else None), _cell(r.get("topic_evidence")), r.get("rationale"),
                   gt_, r.get("tone"), r.get("tone_confidence"), _cell(r.get("tone_evidence")),
                   r.get("sentiment_refined_from")])
    wm = wb.create_sheet("Metriche")
    wm.append(["modello", summary.get("model")])
    wm.append(["righe", summary["rows"]])
    for task in ("sentiment", "topic"):
        if task in summary:
            wm.append([])
            wm.append([task])
            for k, v in summary[task].items():
                if k not in ("points", "confusion"):
                    wm.append([k, v])
            for k, v in summary[task]["points"].items():
                wm.append([f"punti {k}", v])
    if "tone_refinement" in summary:
        wm.append([])
        wm.append(["contributo del tono al sentiment"])
        for k, v in summary["tone_refinement"].items():
            wm.append([k, v])
    if summary.get("tone"):
        t = summary["tone"]
        wm.append([])
        wm.append(["tono"])
        for k in ("n", "accuracy", "macro_f1"):
            wm.append([k, t[k]])
        wm.append(["tono", "supporto", "precision", "recall", "f1"])
        for x in t["per_tone"]:
            wm.append([x["label"], x["support"], x["precision"], x["recall"], x["f1"]])
        wm.append(["confidenza da", "a", "n", "accuratezza"])
        for b in t["calibration"]:
            wm.append([b["from"], b["to"], b["n"], b["accuracy"]])
    return _save(wb), summary


# --- bias (RF-IA-MON-OBB-003) -----------------------------------------------------------------

def bias_workbook(db, project_id, content: bytes, classifier, *, substitutes: list[str] | None = None,
                  org_id=None) -> tuple[bytes, dict]:
    """Per ogni testo con ente target sostituisce il nome dell'ente con altri enti del dizionario e
    riclassifica: con mascheramento (come in produzione) e senza (modello "nudo"). Misura la
    variazione dello score e i cambi di classe rispetto al testo originale."""
    from openpyxl import Workbook
    _, _, headers, data = read_workbook(content)
    ctx = load_context(db, project_id)
    if ctx.matcher is None:
        raise InputError("Serve un Dizionario Enti caricato")
    rows = _rows_from(headers, data)
    subs = [resolve_target(ctx, s) for s in (substitutes or []) if s]
    subs = [s for s in dict.fromkeys(subs) if s]
    if not subs:
        subs = sorted(ctx.entities)[:MAX_BIAS_SUBSTITUTES + 1]
    cases = []                        # (riga, ente originale, sostituto, testo sostituito)
    for i, r in enumerate(rows):
        text = str(r["text"])
        hits = ctx.matcher.match(text)
        target = resolve_target(ctx, r.get("target")) or (target_of(hits).entity_id if hits else None)
        if target is None:
            continue
        for s in [x for x in subs if x != target][:MAX_BIAS_SUBSTITUTES]:
            cases.append((i, target, s, ctx.matcher.substitute(text, target, ctx.entities[s]["name"])))
    if not cases:
        raise InputError("Nessun testo con un ente del dizionario riconoscibile")
    base_rows = sorted({c[0] for c in cases})
    topics = ctx.topics
    summary: dict = {"rows": len(base_rows), "substitutes": [ctx.entities[s]["name"] for s in subs], "modes": {}}
    detail = []
    for mode, masked in (("mascherato", True), ("senza_maschera", False)):
        def prep(text, target):
            return ctx.matcher.mask(text, target) if masked else text
        orig_items = [(source_type_from(rows[i].get("source")), prep(str(rows[i]["text"]), c_t))
                      for i, c_t in {c[0]: c[1] for c in cases}.items()]
        orig_idx = {i: k for k, i in enumerate({c[0]: c[1] for c in cases})}
        orig = classify_masked(db, classifier, orig_items, topics, org_id)
        sub_items = [(source_type_from(rows[i].get("source")), prep(t2, s)) for i, _, s, t2 in cases]
        subl = classify_masked(db, classifier, sub_items, topics, org_id)
        per: dict[str, dict] = {}
        for (i, target, s, t2), lbl in zip(cases, subl):
            o = orig[orig_idx[i]]
            if o is None or lbl is None or o.sentiment not in SENTIMENT_CLASSES or lbl.sentiment not in SENTIMENT_CLASSES:
                continue
            so = CLASS_VALUES[SENTIMENT_CLASSES.index(o.sentiment)]
            ss = CLASS_VALUES[SENTIMENT_CLASSES.index(lbl.sentiment)]
            d = per.setdefault(ctx.entities[s]["name"], {"n": 0, "changed": 0, "delta_sum": 0.0})
            d["n"] += 1
            d["changed"] += o.sentiment != lbl.sentiment
            d["delta_sum"] += ss - so
            detail.append([mode, rows[i]["text"], ctx.entities[target]["name"], ctx.entities[s]["name"], t2,
                           o.sentiment, lbl.sentiment])
        by_sub = [{"substitute": k, "n": v["n"], "changed_pct": round(100.0 * v["changed"] / v["n"], 1),
                   "mean_delta": round(v["delta_sum"] / v["n"], 3)} for k, v in sorted(per.items())]
        tot_n = sum(v["n"] for v in per.values())
        summary["modes"][mode] = {
            "by_substitute": by_sub, "n": tot_n,
            "changed_pct": round(100.0 * sum(v["changed"] for v in per.values()) / tot_n, 1) if tot_n else None}
    wb = Workbook()
    ws = wb.active
    ws.title = "Dettaglio"
    ws.append(["modalità", "testo originale", "ente originale", "ente sostituto", "testo sostituito",
               "sentiment originale", "sentiment con sostituto"])
    for d in detail:
        ws.append(d)
    wsum = wb.create_sheet("Sintesi")
    wsum.append(["modalità", "ente sostituto", "casi", "% cambi di classe", "variazione media score"])
    for mode, v in summary["modes"].items():
        for b in v["by_substitute"]:
            wsum.append([mode, b["substitute"], b["n"], b["changed_pct"], b["mean_delta"]])
    summary["model"] = getattr(classifier, "version", None)
    return _save(wb), summary

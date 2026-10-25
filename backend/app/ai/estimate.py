"""Stima PRIMA di ogni azione AI (F2): quante chiamate, quanti token, quanto costa.

Regola di costruzione: ogni stimatore usa le STESSE funzioni dell'azione vera — il campionamento
(`select_*` negli endpoint, query/lotti dei job) e la costruzione dei messaggi (`build_*` nei moduli
AI). Così stima e realtà non possono divergere: se cambia un prompt o un campione, cambia anche la
stima. I lotti si contano con le costanti vere dei job (importate, mai copiate).

Nessuna chiamata LLM in questo modulo: si costruiscono i messaggi e si contano i caratteri.

La stima deve costare MOLTO meno dell'azione (VM da 3,6 GB; Test01 = 77k righe, 353 MB di testo):
- sotto `LARGE_ROWS` righe (`SAMPLE_ROWS` righe target per i job a lotti) la stima è ESATTA;
- sopra, si legge un sottoinsieme limitato e si marca `approx=True`:
  · sentiment / RepTech «Esegui modello»: le CHIAMATE restano esatte (conteggio SQL ÷ lotto); i
    caratteri si misurano sulle prime `SAMPLE_ROWS` righe con lo stesso generatore e si estrapolano
    (parte fissa per chiamata × chiamate + parte per riga × righe);
  · insight / ask: il contesto si costruisce con le funzioni vere su `_bounded_rows` (≤ `SUBSET_ROWS`
    righe ripartite su TUTTI i giorni, senza leggere il testo, + i `TOP_POSTS` post per reach col
    testo vero; gli altri testi al troncamento massimo del campione) con un margine `CONTEXT_MARGIN`;
  · temi: il campione lo costruisce `sample_for_taxonomy` (la funzione vera) sui `THEME_CANDIDATES`
    post a reach più alta di ogni fascia di sentiment, col testo letto già troncato.
- ogni piano è in cache (`graph_cache.panels`, chiave con data_ver/tax_ver/config: si invalida da
  sola sugli import; i job che mutano i dati sul posto svuotano la cache a fine job).

Ipotesi dichiarate (è una STIMA onesta, non una fattura):
- token in ingresso = ceil(caratteri dei messaggi / 4) — ~4 caratteri per token, la stessa regola
  che `complete()` usa quando il provider non dichiara i token (`_chars_of`/`_estimate_tokens`).
  I tokenizer reali variano (italiano, emoji, JSON): lo scarto tipico è di qualche decina di %.
- token in uscita = chiamate × massimo dichiarato per chiamata (`OUTPUT_TOKENS_MAX`, sotto): ipotesi
  prudente, le risposte reali sono di solito più corte.
- costo = token × prezzo dell'org per il modello (`ai_model_price`, €/Mtok). Nessun prezzo nel codice:
  senza prezzo `cost_eur` è None e `priced` False (mai 0 €), i token restano visibili.
- `approx=True` anche quando l'azione dipende da ciò che l'LLM o un file decideranno:
  · `ask`: 2 chiamate; la seconda dipende dal filtro che l'LLM estrae dalla domanda → si stima col
    contesto del progetto intero + confronto tra i brand tracciati (se ≥2). Stima PRUDENTE, non un
    massimo garantito: l'LLM può citare fino a 6 brand, anche non tracciati.
  · `reptech_monitor` con file (batch/evaluate/bias): il file non arriva alla stima → `rows` righe
    (default il massimo per file, `MAX_BATCH`) di testi al troncamento massimo (`MAX_TEXT_CHARS`;
    le due fonti «post»/«news» hanno la stessa lunghezza), per il bias × sostituti × 2 modalità.
    Stima prudente; testi con molti caratteri da escapare in JSON allungano il prompt reale.
- i job a lotti (sentiment, età, RepTech) assumono che ogni lotto riesca: un lotto fallito viene
  ritentato dal job e costa di nuovo.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, replace
from typing import Callable

from fastapi import HTTPException
from pydantic import BaseModel, ValidationError
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import AuthCtx
from app.ingest.ai.llm import _chars_of
from app.models import Mention, Project

# Soglie (vedi docstring): sopra → sottoinsieme limitato + approx=True
LARGE_ROWS = 10_000          # insight/ask/temi: righe oltre cui non si rifà il fetch completo
SUBSET_ROWS = 5_000          # righe del sottoinsieme del contesto (ripartite sui giorni)
SAMPLE_ROWS = 5_000          # sentiment/RepTech: righe target misurate prima di estrapolare
THEME_CANDIDATES = 1_000     # temi: post a reach più alta per fascia di sentiment (4 fasce)
TOP_POSTS = 10               # post per reach letti col testo vero (top_posts del contesto)
CONTEXT_MARGIN = 1.10        # contesti su sottoinsieme: totali/serie con qualche cifra in meno

# Massimo di token in USCITA per chiamata (ipotesi dichiarate; nessun max_tokens è imposto al provider)
OUTPUT_TOKENS_MAX: dict[str, int] = {
    "mapping": 500,             # JSON {colonna: campo} per ≤40 colonne
    "themes": 2000,             # 8-15 temi con descrizione e 5-12 keyword
    "insight": 1500,            # report JSON (sintesi, temi, anomalie, raccomandazioni)
    "ask": 800,                 # risposta in prosa (la 1ª chiamata, il filtro, è molto più corta)
    "peak_summary": 120,        # 1-2 frasi, ~45 parole
    "sentiment": 200,           # array di 20 numeri
    "sentiment_student": 200,   # idem: il maestro vota il campione in lotti da 20
    "age_refine": 300,          # array di 10 oggetti {band, confidence}
    "brand_suggest": 600,       # ≤12 brand con ≤5 varianti
    "reptech_model_run": 1500,  # 20 oggetti con motivazione, topic e tono
    "reptech_monitor": 1500,    # idem, per lotto
}


@dataclass
class CallPlan:
    calls: int
    input_chars: int
    output_tokens_max: int      # per chiamata
    approx: bool = False
    model: str | None = None    # modello che userà l'azione (None = default dell'org)

    @property
    def tokens_in(self) -> int:
        return math.ceil(self.input_chars / 4)

    @property
    def tokens_out_max(self) -> int:
        return self.calls * self.output_tokens_max


def _plan(feature: str, message_lists, *, approx: bool = False, model: str | None = None,
          margin: float = 1.0) -> CallPlan:
    calls = chars = 0
    for msgs in message_lists:                    # iterato: i lotti non restano tutti in memoria
        calls += 1
        chars += _chars_of(msgs)
    return CallPlan(calls=calls, input_chars=math.ceil(chars * margin),
                    output_tokens_max=OUTPUT_TOKENS_MAX[feature], approx=approx, model=model)


def _extrapolated(feature: str, sampled, n_rows: int, calls: int, *, model: str | None = None) -> CallPlan:
    """`sampled` = (messaggi, righe nel lotto) dei primi lotti veri. Chiamate esatte; caratteri =
    parte fissa (system) media × chiamate + parte per riga (user) media × righe."""
    sys_c = usr_c = calls_s = rows_s = 0
    for msgs, k in sampled:
        calls_s += 1
        rows_s += k
        sys_c += _chars_of(msgs[:-1])
        usr_c += _chars_of(msgs[-1:])
    chars = (sys_c / calls_s * calls + usr_c / rows_s * n_rows) if calls_s and rows_s else 0
    return CallPlan(calls=calls, input_chars=math.ceil(chars), output_tokens_max=OUTPUT_TOKENS_MAX[feature],
                    approx=True, model=model)


def _cached(db: Session, name: str, project_id: int, config: dict | None, extra: tuple, compute):
    """Valore in `graph_cache.panels` (chiave con data_ver/tax_ver/config: si invalida da sola)."""
    from app.api.analytics import _panel_cache_key
    from app.metrics import graph_cache
    key = _panel_cache_key(db, f"ai-estimate:{name}", project_id, config, *extra)
    hit = graph_cache.panels.get(key)
    if hit is not None:
        return replace(hit) if isinstance(hit, CallPlan) else hit
    value = compute()
    graph_cache.panels.put(key, replace(value) if isinstance(value, CallPlan) else value)
    return value


def _count(db: Session, project_id: int, frm, to, channel, ids, exclude_spam: bool = True,
           exclude_duplicates: bool = True) -> int:
    """Righe che il fetch dell'azione vera leggerebbe (stessi filtri di `_rows_stmt`), contate in SQL."""
    from app.api.analytics import _rows_stmt
    stmt = _rows_stmt(project_id, frm, to, channel, exclude_spam, exclude_duplicates, ("id",), ids)
    return int(db.execute(stmt.with_only_columns(func.count(Mention.id))).scalar() or 0)


def _bounded_rows(db: Session, project_id: int, frm, to, channel, ids) -> list[dict]:
    """Sottoinsieme limitato per costruire il contesto con le funzioni vere: ≤ SUBSET_ROWS righe
    ripartite su TUTTI i giorni (le serie giornaliere/settimanali non perdono date), senza leggere il
    testo; i TOP_POSTS post per reach col testo vero (finiscono nei top_posts del contesto); agli altri
    il testo al troncamento massimo del campione (`_TEXT_TRUNC`)."""
    from sqlalchemy import select
    from app.ai.digest import _TEXT_TRUNC
    from app.api.analytics import _MENTION_COLUMNS, _row_to_dict, _rows_stmt
    from app.metrics.sql_summary import _utc_day_expr
    cols = tuple(c for c in _MENTION_COLUMNS if c != "text")
    day = _utc_day_expr(db)
    base = _rows_stmt(project_id, frm, to, channel, True, True, cols, ids)
    n_days = int(db.execute(base.with_only_columns(func.count(func.distinct(day)))).scalar() or 0)
    per_day = max(1, SUBSET_ROWS // max(1, n_days))
    sub = base.add_columns(func.row_number().over(partition_by=day, order_by=Mention.id).label("_rn")).subquery()
    stmt = select(*[sub.c[c] for c in cols]).where(sub.c._rn <= per_day)
    placeholder = "x" * _TEXT_TRUNC
    rows = {r["id"]: {**r, "text": placeholder} for r in (_row_to_dict(cols, rec) for rec in db.execute(stmt))}
    top = (_rows_stmt(project_id, frm, to, channel, True, True, _MENTION_COLUMNS, ids)
           .order_by(Mention.reach.desc().nulls_last(), Mention.engagement.desc().nulls_last(), Mention.id)
           .limit(TOP_POSTS))
    for rec in db.execute(top):
        r = _row_to_dict(_MENTION_COLUMNS, rec)
        rows[r["id"]] = r
    return list(rows.values())


def _validate(model_cls: type[BaseModel], data: dict) -> BaseModel:
    """Stessa validazione pydantic dell'endpoint vero → stesso 422."""
    try:
        return model_cls(**data)
    except ValidationError as exc:
        raise HTTPException(status_code=422,
                            detail=exc.errors(include_url=False, include_context=False)) from exc


def _str(params: dict, key: str) -> str | None:
    v = params.get(key)
    if v is None or v == "":
        return None
    if not isinstance(v, str):
        raise HTTPException(status_code=422, detail=f"Parametro non valido: {key}")
    return v


def _bool(params: dict, key: str, default: bool = True) -> bool:
    v = params.get(key, default)
    if isinstance(v, bool):
        return v
    if isinstance(v, str) and v.lower() in ("true", "1", "false", "0"):
        return v.lower() in ("true", "1")
    raise HTTPException(status_code=422, detail=f"Parametro non valido: {key}")


def _filters(params: dict) -> tuple[str | None, str | None, str | None]:
    return _str(params, "from"), _str(params, "to"), _str(params, "channel")


# --- stimatori (uno per funzione AI; ognuno replica il percorso dell'azione vera) ------------------

def _est_mapping(db: Session, project: Project, ctx: AuthCtx, params: dict) -> CallPlan:
    from app.api.ingest import select_mapping_input
    from app.ingest.ai.mapping_suggest import build_messages
    from app.schemas.ingest import AiMappingRequest
    body = _validate(AiMappingRequest, {"mapping": params.get("mapping")})
    dataset_id = params.get("dataset_id")
    if not isinstance(dataset_id, int) or isinstance(dataset_id, bool):
        raise HTTPException(status_code=422, detail="Parametro non valido: dataset_id")
    selected = select_mapping_input(db, project.id, dataset_id, body.mapping)
    if selected is None:
        return _plan("mapping", [])
    headers, sample_rows, unresolved = selected
    return _plan("mapping", [build_messages(headers, sample_rows, unresolved)])     # modello di default


def _theme_candidates(db: Session, project_id: int, exclude_spam: bool, exclude_duplicates: bool) -> list[dict]:
    """Progetti grandi: i THEME_CANDIDATES post a reach più alta di ogni fascia di sentiment (le stesse
    fasce di `sample_for_taxonomy`), col testo letto già troncato a `_SAMPLE_TRUNC`."""
    from sqlalchemy import and_
    from app.ai.themes import _SAMPLE_TRUNC
    from app.api.analytics import _rows_stmt
    s = Mention.sentiment
    buckets = (s > 0.33, s < -0.33, s.is_(None), and_(s.isnot(None), s <= 0.33, s >= -0.33))
    cols = ("id", "sentiment", "reach")
    out: list[dict] = []
    for cond in buckets:
        stmt = (_rows_stmt(project_id, None, None, None, exclude_spam, exclude_duplicates, cols, None)
                .add_columns(func.substr(Mention.text, 1, _SAMPLE_TRUNC).label("text"))
                .where(Mention.text.isnot(None), cond)
                .order_by(Mention.reach.desc().nulls_last(), Mention.id).limit(THEME_CANDIDATES))
        out += [dict(zip((*cols, "text"), rec)) for rec in db.execute(stmt)]
    return out


def _est_themes(db: Session, project: Project, ctx: AuthCtx, params: dict) -> CallPlan:
    from app.ai.themes import build_taxonomy_messages, sample_for_taxonomy
    from app.api.analytics import _get_or_seed_config
    from app.api.themes import select_theme_sample, theme_exclude_terms
    spam, dup, model = _bool(params, "exclude_spam"), _bool(params, "exclude_duplicates"), _str(params, "model")

    def compute() -> CallPlan:
        n = _count(db, project.id, None, None, None, None, spam, dup)
        if n == 0:
            return _plan("themes", [], model=model)
        if n <= LARGE_ROWS:
            _, sample, _, exclude_terms = select_theme_sample(db, project.id, spam, dup)
            return _plan("themes", [build_taxonomy_messages(sample, exclude_terms)], model=model)
        sample = sample_for_taxonomy(_theme_candidates(db, project.id, spam, dup))
        _, exclude_terms = theme_exclude_terms(db, project.id)
        return _plan("themes", [build_taxonomy_messages(sample, exclude_terms)], model=model, approx=True)
    config = _get_or_seed_config(db, project.id).config
    return _cached(db, "themes", project.id, config, (spam, dup, model), compute)


def _est_insight(db: Session, project: Project, ctx: AuthCtx, params: dict) -> CallPlan:
    from app.ai.digest import build_digest
    from app.ai.insight import build_insight_messages
    from app.api.analytics import _get_or_seed_config
    from app.api.output import select_insight_input
    frm, to, channel = _filters(params)
    model = _str(params, "model")
    config = _get_or_seed_config(db, project.id).config

    def compute() -> CallPlan:
        n = _count(db, project.id, frm, to, channel, None)
        if n == 0:
            return _plan("insight", [], model=model)
        if n <= LARGE_ROWS:
            rows, cfg = select_insight_input(db, project.id, frm, to, channel)
            return _plan("insight", [build_insight_messages(build_digest(rows, cfg))], model=model)
        rows = _bounded_rows(db, project.id, frm, to, channel, None)
        return _plan("insight", [build_insight_messages(build_digest(rows, config))], model=model,
                     approx=True, margin=CONTEXT_MARGIN)
    return _cached(db, "insight", project.id, config, (frm, to, channel, model), compute)


def _ask_context_len(db: Session, project_id: int, ids: list[int] | None, config: dict) -> int | None:
    """Lunghezza del JSON dei fatti della 2ª chiamata (None = nessuna riga → nessuna 2ª chiamata):
    progetto intero + confronto tra i brand tracciati; sopra LARGE_ROWS su `_bounded_rows` + margine."""
    from app.api.analytics import _fetch_rows
    from app.api.ask import _validate_brands, build_ask_context
    n = _count(db, project_id, None, None, None, ids)
    if n == 0:
        return None
    large = n > LARGE_ROWS
    rows = (_bounded_rows(db, project_id, None, None, None, ids) if large
            else _fetch_rows(db, project_id, None, None, None, ids=ids))
    tracked = config.get("tracked_brands") or []
    brands = _validate_brands([b.get("name") for b in tracked if isinstance(b, dict)])
    qa_context, _ = build_ask_context(db, project_id, rows, brands)
    length = len(json.dumps(qa_context, ensure_ascii=False, default=str))
    return math.ceil(length * CONTEXT_MARGIN) if large else length


def _est_ask(db: Session, project: Project, ctx: AuthCtx, params: dict) -> CallPlan:
    """Stima prudente (approx): 1ª chiamata esatta; 2ª col contesto del progetto intero (in cache: si
    memorizza solo la LUNGHEZZA del JSON dei fatti, la domanda cambia ogni volta)."""
    from app.ai.ask import build_answer_messages, build_extract_messages
    from app.api.analytics import _get_or_seed_config, _norm_brand
    from app.api.ask import AskRequest, select_ask_inputs
    req = _validate(AskRequest, {"question": params.get("question"), "model": _str(params, "model")})
    brand = _str(params, "brand")
    ids, channels, date_min, date_max = select_ask_inputs(db, project.id, brand)
    config = _get_or_seed_config(db, project.id).config
    ctx_len = _cached(db, "ask", project.id, config, (_norm_brand(brand),),
                      lambda: (_ask_context_len(db, project.id, ids, config),))[0]
    plan = _plan("ask", [build_extract_messages(req.question, channels, date_min, date_max)],
                 approx=True, model=req.model)
    if ctx_len is not None:
        # stessi messaggi della 2ª chiamata vera, con i fatti al posto di "{}" (json.dumps({}) = 2 caratteri)
        plan.calls += 1
        plan.input_chars += _chars_of(build_answer_messages(req.question, {})) - 2 + ctx_len
    return plan


def _est_peak_summary(db: Session, project: Project, ctx: AuthCtx, params: dict) -> CallPlan:
    from app.ai.peak_summary import build_peak_messages
    from app.api.analytics import select_peak_input
    week_start = _str(params, "week_start")
    if week_start is None:
        raise HTTPException(status_code=422, detail="week_start non valido (atteso YYYY-MM-DD).")
    polarity = _str(params, "polarity")
    theme, rows = select_peak_input(db, project.id, week_start, *_filters(params),
                                    _bool(params, "exclude_spam"), _bool(params, "exclude_duplicates"),
                                    polarity, _str(params, "brand"))
    msgs = [build_peak_messages(theme, rows, polarity)] if rows else []
    return _plan("peak_summary", msgs, model=_str(params, "model"))


def _est_sentiment(db: Session, project: Project, ctx: AuthCtx, params: dict) -> CallPlan:
    """Lotti del job (`_BATCH` testi in ordine di id): chiamate = ceil(righe target / _BATCH), esatte.
    Il testo si legge già troncato in SQL allo stesso limite del prompt (`_MAX_TEXT_CHARS`) → messaggi
    identici; sopra SAMPLE_ROWS righe si misurano solo le prime (stesso generatore) e si estrapola."""
    from app.ai.sentiment import _MAX_TEXT_CHARS, build_messages
    from app.api.sentiment import _BATCH, sentiment_target_query

    def batches(limit: int | None):
        batch: list[str] = []
        q = sentiment_target_query(db, project.id, func.substr(Mention.text, 1, _MAX_TEXT_CHARS))
        if limit is not None:
            q = q.limit(limit)
        for (text,) in q.yield_per(1000):
            batch.append(text)
            if len(batch) == _BATCH:
                yield build_messages(batch), len(batch)
                batch = []
        if batch:
            yield build_messages(batch), len(batch)

    def compute() -> CallPlan:
        n = int(sentiment_target_query(db, project.id, func.count(Mention.id)).order_by(None).scalar() or 0)
        if n <= SAMPLE_ROWS:
            return _plan("sentiment", (m for m, _ in batches(None)))                 # modello di default
        return _extrapolated("sentiment", batches(SAMPLE_ROWS), n, math.ceil(n / _BATCH))
    return _cached(db, "sentiment", project.id, None, (), compute)


def _est_age_refine(db: Session, project: Project, ctx: AuthCtx, params: dict) -> CallPlan:
    from app.ai.age_estimator import build_messages
    from app.api.age_llm import TOP_N_MAX, TOP_N_MIN, _DEFAULT_TOP_N, _top_authors, age_profile_batches
    top_n = params.get("top_n", _DEFAULT_TOP_N)
    if not isinstance(top_n, int) or isinstance(top_n, bool) or not TOP_N_MIN <= top_n <= TOP_N_MAX:
        raise HTTPException(status_code=422, detail=f"top_n deve essere tra {TOP_N_MIN} e {TOP_N_MAX}")

    def compute() -> CallPlan:
        authors = _top_authors(db, project.id, top_n)
        return _plan("age_refine", (build_messages(profiles)
                                    for _, profiles in age_profile_batches(db, project.id, authors)))
    return _cached(db, "age_refine", project.id, None, (top_n,), compute)


def _est_brand_suggest(db: Session, project: Project, ctx: AuthCtx, params: dict) -> CallPlan:
    from app.ai.brand_suggest import build_messages
    from app.api.analytics import _get_or_seed_config
    from app.api.brands import brand_suggest_cache_key, select_brand_sample
    from app.metrics import graph_cache
    model = _str(params, "model")
    config = _get_or_seed_config(db, project.id).config or {}
    if graph_cache.panels.get(brand_suggest_cache_key(db, project.id, config, model)) is not None:
        return _plan("brand_suggest", [], model=model)          # risultato in cache: nessuna chiamata

    def compute() -> CallPlan:
        rows, sample = select_brand_sample(db, project.id)        # già limitato: _VERIFY_MAX righe
        msgs = [build_messages([r["text"] for r in sample])] if rows else []
        return _plan("brand_suggest", msgs, model=model)
    return _cached(db, "brand_suggest", project.id, config, (model,), compute)


def _reptech(db: Session, project: Project, ctx: AuthCtx) -> None:
    from app.api.reptech import _reptech_project
    _reptech_project(db, project.id, ctx)


def _est_reptech_model_run(db: Session, project: Project, ctx: AuthCtx, params: dict) -> CallPlan:
    """Le righe che il job classificherebbe (senza predizione di QUESTA versione del modello), a
    lotti di `batch_size` del classificatore, con il testo mascherato vero."""
    from app.api.reptech_monitor import ModelRunIn, model_run_classifier
    from app.reptech import registry
    from app.reptech.classifier import (_TopicVersions, chunk_items, classifier_messages,
                                        iter_target_chunks, prediction_targets)
    from app.reptech.enrich import _Versions
    _reptech(db, project, ctx)
    body = _validate(ModelRunIn, {"backend": params.get("backend", "llm"),
                                  "llm_model": _str(params, "llm_model") or _str(params, "model")})
    clf = model_run_classifier(db, ctx, body.backend, body.llm_model)
    if getattr(clf, "backend", None) != "llm":
        return _plan("reptech_model_run", [])                    # lessicale: nessuna chiamata AI
    existing = registry.find_model(db, project.id, clf.version)
    base = prediction_targets(db, project.id, existing.id if existing else None)

    def chunks(max_chunks: int | None):
        ents, topic_versions = _Versions(db, project.id), _TopicVersions(db, project.id)
        for k, chunk in enumerate(iter_target_chunks(base, clf.batch_size)):
            if max_chunks is not None and k >= max_chunks:
                return
            items, topics = chunk_items(chunk, ents, topic_versions)
            yield classifier_messages(items, topics), len(items)

    def compute() -> CallPlan:
        n = base.count()
        if n <= SAMPLE_ROWS:
            return _plan("reptech_model_run", (m for m, _ in chunks(None)), model=clf.model)
        return _extrapolated("reptech_model_run", chunks(max(1, SAMPLE_ROWS // clf.batch_size)), n,
                             math.ceil(n / clf.batch_size), model=clf.model)
    return _cached(db, "reptech_model_run", project.id, None,
                   (clf.version, existing.id if existing else None), compute)


def _est_reptech_monitor(db: Session, project: Project, ctx: AuthCtx, params: dict) -> CallPlan:
    from app.api.reptech_monitor import AnalyzeIn, _llm_classifier
    from app.reptech import monitor as mon
    from app.reptech.classifier import classifier_messages
    from app.reptech.core.llm_labeler import MAX_TEXT_CHARS, system_prompt, user_prompt
    _reptech(db, project, ctx)
    action = params.get("action", "analyze")
    if action not in ("analyze", "batch", "evaluate", "bias"):
        raise HTTPException(status_code=422, detail="action deve essere analyze, batch, evaluate o bias")
    model_id = params.get("model_id")
    if model_id is not None and (not isinstance(model_id, int) or isinstance(model_id, bool)):
        raise HTTPException(status_code=422, detail="Parametro non valido: model_id")
    analysis = params.get("analysis", "all")
    try:
        mon.check_analysis(analysis)
    except mon.InputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if action == "analyze":
        body = _validate(AnalyzeIn, {k: params.get(k) for k in ("text", "target", "source")
                                     if params.get(k) is not None} | {"analysis": analysis, "model_id": model_id})
        from app.reptech.field_rules import enforce
        enforce(db, project.id, {"playground.testo": body.text})
    uses_llm = not (action == "batch" and analysis == "topic") and not (action == "analyze" and analysis == "topic")
    clf = _llm_classifier(db, project.id, model_id, ctx) if uses_llm else None
    if clf is None or getattr(clf, "backend", None) != "llm":
        return _plan("reptech_monitor", [])                      # lessicale o solo topic: nessuna chiamata
    size = mon.batch_size_of(clf)
    ctx_m = mon.load_context(db, project.id)
    if action == "analyze":
        prepared = mon.prepare_rows(ctx_m, [{"text": body.text, "target": body.target, "source": body.source}])
        keys = mon.distinct_items([(st, mt) for _, st, _, _, mt in prepared])
        return _plan("reptech_monitor", (classifier_messages(batch, ctx_m.topics)
                                         for _, batch in mon.masked_batches(keys, size)), model=clf.model)
    # file non disponibile alla stima: `rows` testi al troncamento massimo (stima prudente)
    rows = params.get("rows", mon.MAX_BATCH)
    if not isinstance(rows, int) or isinstance(rows, bool) or not 1 <= rows <= mon.MAX_BATCH:
        raise HTTPException(status_code=422, detail=f"rows deve essere tra 1 e {mon.MAX_BATCH}")
    groups = [rows]
    if action == "bias":
        subs = params.get("substitutes") or []
        if isinstance(subs, str):                                # come il campo del form: "a, b"
            subs = [x.strip() for x in subs.split(",") if x.strip()]
        n_subs = min(len(subs) if isinstance(subs, list) and subs else len(ctx_m.entities),
                     mon.MAX_BIAS_SUBSTITUTES)
        groups = [rows, rows * n_subs] * 2                       # originali + sostituiti, × 2 modalità
    sys_chars = len(system_prompt(ctx_m.topics))
    calls = chars = 0
    for n in groups:
        for i in range(0, n, size):
            k = min(size, n - i)
            calls += 1
            chars += sys_chars + len(user_prompt([("news", "x" * MAX_TEXT_CHARS)] * k))
    return CallPlan(calls=calls, input_chars=chars, output_tokens_max=OUTPUT_TOKENS_MAX["reptech_monitor"],
                    approx=True, model=clf.model)


def _est_sentiment_student(db: Session, project: Project, ctx: AuthCtx, params: dict) -> CallPlan:
    """Il maestro vota SOLO il campione (≤ STUDENT_SAMPLE testi, stessa selezione del job): chiamate e
    messaggi esatti; il resto lo vota l'allievo locale, senza AI."""
    from app.ai.sentiment import build_messages
    from app.api.sentiment import _BATCH, student_sample

    def compute() -> CallPlan:
        texts = [t for _, t in student_sample(db, project.id)]
        return _plan("sentiment_student",
                     (build_messages(texts[i:i + _BATCH]) for i in range(0, len(texts), _BATCH)))
    return _cached(db, "sentiment_student", project.id, None, (), compute)


ESTIMATORS: dict[str, Callable[[Session, Project, AuthCtx, dict], CallPlan]] = {
    "mapping": _est_mapping,
    "themes": _est_themes,
    "insight": _est_insight,
    "ask": _est_ask,
    "peak_summary": _est_peak_summary,
    "sentiment": _est_sentiment,
    "sentiment_student": _est_sentiment_student,
    "age_refine": _est_age_refine,
    "brand_suggest": _est_brand_suggest,
    "reptech_model_run": _est_reptech_model_run,
    "reptech_monitor": _est_reptech_monitor,
}

# stesse restrizioni di ruolo delle azioni vere (Supervisor = admin/owner)
ADMIN_FEATURES = frozenset({"brand_suggest", "reptech_model_run", "reptech_monitor"})

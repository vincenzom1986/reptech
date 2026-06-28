# Arricchimento dati + qualità temi — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Sfruttare colonne ad alto valore oggi inutilizzate (nel `raw`) di Sprinklr/Brandwatch, migliorare la qualità dei temi (no spam, no ricorrenze promozionali), e aggiungere 2 pannelli + 2 grafici d'impatto alla Dashboard.

**Architecture:** Promuovere 4 campi a colonne canoniche `Mention` (`spam`/`influencer_score`/`domain`/`gender`) con alias di mapping e backfill idempotente dal `raw`; un filtro globale `exclude_spam` threadato come gli altri filtri; near-dedup + prompt + flag-diversità sui temi; nuove aggregazioni pure **con parità SQL** esposte nel summary; componenti frontend per pannelli, grafici e toggle.

**Tech Stack:** FastAPI + SQLAlchemy 2.0 + Alembic + Polars (backend), React + TS + Vite + Recharts + shadcn/ui (frontend), pytest + vitest.

## Global Constraints
- I numeri sono SEMPRE calcolati dal backend, MAI dall'LLM.
- Ogni nuova aggregazione ha **parità pure/SQL** verificata da test (oracolo = funzione pura su righe filtrate).
- Performante su ~57k righe: aggregare in SQL dove possibile; il `raw` NON entra nelle query analitiche (`_fetch_rows` non lo carica).
- Backend test: `cd backend && .venv/bin/python -m pytest`. Frontend: `cd frontend && npx vitest run`; build `npm run build`.
- Trailer commit ESATTO: `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.
- `exclude_spam` default **true** ovunque; `spam IS NOT TRUE` (NULL = non-spam, le righe senza flag NON vengono scartate).
- Convenzioni esistenti: alias mapping in forma spaziata-minuscola (post `_match_normalize`); funzioni pure in `app/metrics/`, mirror SQL in `sql_summary.py`/`sql_indices.py`; parità intera-dict nei test.

## File Structure
- `backend/app/models/mention.py` — +4 colonne.
- `backend/app/ingest/normalize.py` — FIELD_TYPES + `_coerce_bool` + FIELD_DESCRIPTIONS.
- `backend/app/ingest/mapping.py` — FIELD_ALIASES +4 campi.
- `backend/alembic/versions/<nuova>.py` + `backend/app/migrations_support.py` — migrazione + backfill.
- `backend/app/metrics/sql_summary.py` (`_summary_where`, `sql_summary`), `backend/app/api/analytics.py` (`_fetch_rows`, `_MENTION_COLUMNS`, endpoint), `backend/app/metrics/sql_indices.py` — filtro `exclude_spam`.
- `backend/app/ai/themes.py` — near-dedup + prompt.
- `backend/app/metrics/themes.py` — flag diversità in `_theme_metrics`.
- `backend/app/metrics/insights.py` (+ mirror `sql_summary.py`) — `top_influencers`, `domain_breakdown`, `media_type_breakdown`.
- `frontend/src/api.ts`, `components/dashboard/{TopInfluencers,DomainMediaPanel,SentimentOverTime}.tsx`, `components/themes/{ThemeBubble,ThemeCard,ThemesPanel}.tsx`, `App.tsx`/`Filters` — toggle + pannelli + grafici + UI diversità.

---

### Task 1: Campi canonici + coerce bool

**Files:**
- Modify: `backend/app/models/mention.py` (dopo `country`, riga ~44)
- Modify: `backend/app/ingest/normalize.py` (`FIELD_TYPES`, `FIELD_DESCRIPTIONS`, nuovo `_coerce_bool`, `coerce_value`)
- Test: `backend/tests/test_normalize_enrichment.py` (nuovo)

**Interfaces:**
- Produces: colonne `Mention.spam:bool|None`, `Mention.influencer_score:float|None`, `Mention.domain:str|None`, `Mention.gender:str|None`; `FIELD_TYPES` include `spam="bool"`, `influencer_score="float"`, `domain="str"`, `gender="str"`; `coerce_value("spam", v)` → bool|None.

- [ ] **Step 1: Test** — `backend/tests/test_normalize_enrichment.py`:
```python
from app.ingest.normalize import coerce_value, FIELD_TYPES, normalize_dataframe
import polars as pl

def test_coerce_bool_variants():
    assert coerce_value("spam", "true") is True
    assert coerce_value("spam", "Yes") is True
    assert coerce_value("spam", "1") is True
    assert coerce_value("spam", "si") is True
    assert coerce_value("spam", "false") is False
    assert coerce_value("spam", "No") is False
    assert coerce_value("spam", "0") is False
    assert coerce_value("spam", "") is None
    assert coerce_value("spam", None) is None
    assert coerce_value("spam", "boh") is None

def test_new_fields_in_field_types():
    assert FIELD_TYPES["spam"] == "bool"
    assert FIELD_TYPES["influencer_score"] == "float"
    assert FIELD_TYPES["domain"] == "str"
    assert FIELD_TYPES["gender"] == "str"

def test_normalize_maps_new_fields():
    df = pl.DataFrame({"S": ["true"], "Inf": ["88.5"], "Dom": ["x.com"], "G": ["male"], "T": ["ciao"]})
    mapping = {"S": "spam", "Inf": "influencer_score", "Dom": "domain", "G": "gender", "T": "text"}
    rows = normalize_dataframe(df, mapping)
    assert rows[0]["spam"] is True
    assert rows[0]["influencer_score"] == 88.5
    assert rows[0]["domain"] == "x.com"
    assert rows[0]["gender"] == "male"
```

- [ ] **Step 2: Run, expect FAIL** — `.venv/bin/python -m pytest tests/test_normalize_enrichment.py -v` (KeyError/None mismatch).

- [ ] **Step 3: Model** — in `backend/app/models/mention.py`, dopo la riga `country: ...` (~44):
```python
    spam: Mapped[bool | None] = mapped_column(Boolean, default=None)
    influencer_score: Mapped[float | None] = mapped_column(Float, default=None)
    domain: Mapped[str | None] = mapped_column(Text, default=None)
    gender: Mapped[str | None] = mapped_column(Text, default=None)
```
Assicurarsi che `Boolean` sia importato da sqlalchemy (lo è già in `user.py`; aggiungerlo all'import di `mention.py` se assente).

- [ ] **Step 4: normalize.py** — aggiungere a `FIELD_TYPES` (dopo `"country": "str",`):
```python
    "spam": "bool",
    "influencer_score": "float",
    "domain": "str",
    "gender": "str",
```
Aggiungere a `FIELD_DESCRIPTIONS`:
```python
    "spam": "Flag spam/junk (true/false)",
    "influencer_score": "Punteggio di influenza dell'autore",
    "domain": "Dominio/sito della fonte",
    "gender": "Genere dell'autore (dove noto)",
```
Aggiungere `_coerce_bool` (dopo `_coerce_float`):
```python
_BOOL_TRUE = {"true", "vero", "yes", "si", "sì", "1", "y", "t"}
_BOOL_FALSE = {"false", "falso", "no", "0", "n", "f"}


def _coerce_bool(value: object) -> bool | None:
    if _is_blank(value):
        return None
    if isinstance(value, bool):
        return value
    s = str(value).strip().lower()
    if s in _BOOL_TRUE:
        return True
    if s in _BOOL_FALSE:
        return False
    return None
```
In `coerce_value`, aggiungere il ramo prima del `return _coerce_str(value)`:
```python
    if tag == "bool":
        return _coerce_bool(value)
```

- [ ] **Step 5: Run, expect PASS** — `.venv/bin/python -m pytest tests/test_normalize_enrichment.py -v`.

- [ ] **Step 6: Commit**
```bash
git add backend/app/models/mention.py backend/app/ingest/normalize.py backend/tests/test_normalize_enrichment.py
git commit -m "feat(data): campi canonici spam/influencer_score/domain/gender + coerce bool"
```

---

### Task 2: Alias di mapping Sprinklr/BW

**Files:**
- Modify: `backend/app/ingest/mapping.py` (`FIELD_ALIASES`, ~riga 16-49)
- Test: `backend/tests/test_mapping_enrichment.py` (nuovo)

**Interfaces:**
- Consumes: `FIELD_TYPES` con i 4 nuovi campi (Task 1).
- Produces: `FIELD_ALIASES` con entry per `spam`/`influencer_score`/`domain`/`gender`; header Sprinklr riconosciuti dall'euristica.

- [ ] **Step 1: Test** — `backend/tests/test_mapping_enrichment.py`:
```python
from app.ingest.mapping import propose_mapping
from app.ingest.ai.mapping_suggest import FakeMappingSuggester

def _canon(headers):
    proposals = propose_mapping(headers, sample_rows=[], template=None, suggester=FakeMappingSuggester({}))
    return {p.column: p.canonical_field for p in proposals}

def test_sprinklr_enrichment_headers_mapped():
    m = _canon(["Spam", "SenderInfluencerScore", "Domain", "SenderGender", "SocialNetwork", "MediaTypeList"])
    assert m["Spam"] == "spam"
    assert m["SenderInfluencerScore"] == "influencer_score"
    assert m["Domain"] == "domain"
    assert m["SenderGender"] == "gender"
    assert m["SocialNetwork"] == "channel"
    assert m["MediaTypeList"] == "media_type"
```
> NB: verificare la firma reale di `propose_mapping` (potrebbe non richiedere `suggester` se le euristiche bastano). Adattare la chiamata del test alla firma corrente; l'asserzione sui campi resta.

- [ ] **Step 2: Run, expect FAIL** — `.venv/bin/python -m pytest tests/test_mapping_enrichment.py -v`.

- [ ] **Step 3: Aggiungere alias** — in `FIELD_ALIASES` (mapping.py):
```python
    "spam": {"spam", "is spam", "junk", "spam flag"},
    "influencer_score": {"influencer score", "sender influencer score", "influence score", "klout", "influence"},
    "domain": {"domain", "dominio", "site", "sito", "source domain", "website"},
    "gender": {"gender", "genere", "sesso", "sender gender", "author gender"},
```
Gli alias sono in forma spaziata-minuscola (dopo `_match_normalize`: es. `SenderInfluencerScore`→`sender influencer score`). `SocialNetwork`/`MediaTypeList` sono già coperti da `channel`/`media_type` (verificare; `social network` è già in `channel`, `media type list` già in `media_type`).

- [ ] **Step 4: Run, expect PASS** — `.venv/bin/python -m pytest tests/test_mapping_enrichment.py -v`.

- [ ] **Step 5: Commit**
```bash
git add backend/app/ingest/mapping.py backend/tests/test_mapping_enrichment.py
git commit -m "feat(ingest): alias mapping Sprinklr/BW per spam/influencer_score/domain/gender"
```

---

### Task 3: Migrazione + backfill dal raw

**Files:**
- Create: `backend/alembic/versions/<rev>_enrichment_fields.py`
- Modify: `backend/app/migrations_support.py` (nuovo helper puro)
- Test: `backend/tests/test_enrichment_backfill.py` (nuovo)

**Interfaces:**
- Consumes: colonne modello (Task 1), `FIELD_ALIASES` (Task 2), `coerce_value` (Task 1).
- Produces: `backfill_enrichment_from_raw(conn) -> int` (n righe aggiornate); migrazione `<rev>` con `down_revision = a5ed33b45839`.

- [ ] **Step 1: Test** — `backend/tests/test_enrichment_backfill.py`:
```python
import json
from sqlalchemy import create_engine, text
from app.db import Base
from app import models  # noqa: F401
from app.migrations_support import backfill_enrichment_from_raw

def _engine():
    e = create_engine("sqlite://"); Base.metadata.create_all(e); return e

def test_backfill_populates_and_is_idempotent():
    e = _engine()
    with e.begin() as c:
        c.execute(text("INSERT INTO organizations (name) VALUES ('O')"))
        c.execute(text("INSERT INTO projects (name, org_id) VALUES ('P', 1)"))
        raw = json.dumps({"Spam": "false", "SenderInfluencerScore": "73.2", "Domain": "news.it", "SenderGender": "female"})
        c.execute(text("INSERT INTO mentions (project_id, raw) VALUES (1, :r)"), {"r": raw})
    n1 = 0
    with e.begin() as c:
        n1 = backfill_enrichment_from_raw(c)
    with e.connect() as c:
        row = c.execute(text("SELECT spam, influencer_score, domain, gender FROM mentions")).first()
    assert row[0] == 0  # False (SQLite bool→0)
    assert abs(row[1] - 73.2) < 1e-6
    assert row[2] == "news.it"
    assert row[3] == "female"
    with e.begin() as c:
        n2 = backfill_enrichment_from_raw(c)  # idempotente
    assert n1 == 1 and n2 == 0
```

- [ ] **Step 2: Run, expect FAIL** — `.venv/bin/python -m pytest tests/test_enrichment_backfill.py -v` (ImportError).

- [ ] **Step 3: Helper** — in `backend/app/migrations_support.py`:
```python
def backfill_enrichment_from_raw(conn) -> int:
    """Popola spam/influencer_score/domain/gender dal raw (alias-aware), solo dove NULL. Idempotente."""
    import json
    from app.ingest.mapping import FIELD_ALIASES
    from app.ingest.mapping import _match_normalize
    from app.ingest.normalize import coerce_value

    fields = ("spam", "influencer_score", "domain", "gender")
    # alias normalizzati -> campo
    alias_to_field = {}
    for f in fields:
        for a in FIELD_ALIASES.get(f, set()):
            alias_to_field[a] = f

    rows = conn.execute(text(
        "SELECT id, raw FROM mentions WHERE raw IS NOT NULL AND "
        "(spam IS NULL AND influencer_score IS NULL AND domain IS NULL AND gender IS NULL)"
    )).fetchall()
    updated = 0
    for mid, raw in rows:
        try:
            data = raw if isinstance(raw, dict) else json.loads(raw)
        except (TypeError, ValueError):
            continue
        vals = {f: None for f in fields}
        for k, v in data.items():
            f = alias_to_field.get(_match_normalize(k))
            if f and vals[f] is None:
                vals[f] = coerce_value(f, v)
        if any(vals[f] is not None for f in fields):
            conn.execute(text(
                "UPDATE mentions SET spam=:s, influencer_score=:i, domain=:d, gender=:g WHERE id=:id"
            ), {"s": vals["spam"], "i": vals["influencer_score"], "d": vals["domain"], "g": vals["gender"], "id": mid})
            updated += 1
    return updated
```
> NB: `_match_normalize` è già definito in mapping.py; se è "privato" ma importabile va bene (stesso package). Se la firma di `_match_normalize` differisce, adattare.

- [ ] **Step 4: Migrazione** — `alembic revision -m "enrichment fields"` poi nel file generato:
```python
down_revision = "a5ed33b45839"

def upgrade():
    op.add_column("mentions", sa.Column("spam", sa.Boolean(), nullable=True))
    op.add_column("mentions", sa.Column("influencer_score", sa.Float(), nullable=True))
    op.add_column("mentions", sa.Column("domain", sa.Text(), nullable=True))
    op.add_column("mentions", sa.Column("gender", sa.Text(), nullable=True))
    from app.migrations_support import backfill_enrichment_from_raw
    backfill_enrichment_from_raw(op.get_bind())

def downgrade():
    for c in ("gender", "domain", "influencer_score", "spam"):
        op.drop_column("mentions", c)
```

- [ ] **Step 5: Run, expect PASS** — `.venv/bin/python -m pytest tests/test_enrichment_backfill.py -v` + full suite verde.

- [ ] **Step 6: Commit**
```bash
git add backend/alembic/versions backend/app/migrations_support.py backend/tests/test_enrichment_backfill.py
git commit -m "feat(data): migrazione campi enrichment + backfill idempotente dal raw"
```

---

### Task 4: Filtro globale exclude_spam (backend)

**Files:**
- Modify: `backend/app/metrics/sql_summary.py` (`_summary_where` riga ~23, `sql_summary` riga ~335), `backend/app/api/analytics.py` (`_fetch_rows` riga 85, `_MENTION_COLUMNS` riga 17, endpoint), `backend/app/metrics/sql_indices.py` (`sql_indices`), `backend/app/api/themes.py` (endpoint che filtrano).
- Test: `backend/tests/test_exclude_spam.py` (nuovo)

**Interfaces:**
- Produces: `_summary_where(project_id, frm, to, channel, exclude_spam=True)`, `_fetch_rows(db, project_id, frm, to, channel, exclude_spam=True)`, `sql_summary(...)`/`sql_indices(...)` con `exclude_spam`, endpoint con `exclude_spam: bool = Query(True)`. `spam` in `_MENTION_COLUMNS`.

- [ ] **Step 1: Test** — `backend/tests/test_exclude_spam.py`:
```python
from datetime import datetime, timezone
from sqlalchemy.orm import sessionmaker
from app.models import Mention, Project
from app.metrics.sql_summary import sql_summary, _summary_where
from app.metrics.indices import DEFAULT_INDEX_CONFIG

def _seed(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="P", org_id=db_org_id); s.add(p); s.flush()
        s.add_all([
            Mention(project_id=p.id, channel="x", sentiment=1.0, reach=10, spam=False, text="vero",
                    published_at=datetime(2026,5,1,tzinfo=timezone.utc)),
            Mention(project_id=p.id, channel="x", sentiment=-1.0, reach=10, spam=True, text="spammm",
                    published_at=datetime(2026,5,1,tzinfo=timezone.utc)),
            Mention(project_id=p.id, channel="x", sentiment=0.0, reach=10, spam=None, text="nullo",
                    published_at=datetime(2026,5,1,tzinfo=timezone.utc)),
        ]); s.commit(); return p.id

def test_exclude_spam_default_drops_spam_keeps_null(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    db = sessionmaker(bind=db_engine)()
    on = sql_summary(db, pid, None, None, None, DEFAULT_INDEX_CONFIG, exclude_spam=True)
    off = sql_summary(db, pid, None, None, None, DEFAULT_INDEX_CONFIG, exclude_spam=False)
    assert on["total_mentions"] == 2   # spam escluso, NULL tenuto
    assert off["total_mentions"] == 3
    db.close()
```

- [ ] **Step 2: Run, expect FAIL** (TypeError: unexpected kwarg `exclude_spam`).

- [ ] **Step 3: `_summary_where`** — firma e corpo:
```python
def _summary_where(project_id, frm, to, channel, exclude_spam: bool = True) -> list:
    conds = [Mention.project_id == project_id]
    ...  # frm/to/channel invariati
    if exclude_spam:
        conds.append(Mention.spam.isnot(True))
    return conds
```
`sql_summary(db, project_id, frm, to, channel, config, exclude_spam: bool = True)` passa `exclude_spam` a `_summary_where`. Idem `sql_indices(...)` e i suoi `_summary_where`/`_peak_week_rows` (passare exclude_spam).

- [ ] **Step 4: `_fetch_rows` + `_MENTION_COLUMNS`** — aggiungere `"spam"` a `_MENTION_COLUMNS`; firma `_fetch_rows(db, project_id, frm, to, channel, exclude_spam: bool = True)` con:
```python
    if exclude_spam:
        stmt = stmt.where(Mention.spam.isnot(True))
```

- [ ] **Step 5: Endpoint** — in `analytics.py` (summary/wordcloud/indices) aggiungere parametro:
```python
    exclude_spam: bool = Query(True),
```
e passarlo a `sql_summary`/`_fetch_rows`/`sql_indices`. Stessa cosa per gli endpoint temi in `app/api/themes.py` che usano `_fetch_rows`/`_summary_where` (generate/get/mentions): aggiungere `exclude_spam: bool = Query(True)` e propagarlo.

- [ ] **Step 6: Run, expect PASS** + full suite verde.

- [ ] **Step 7: Commit**
```bash
git add backend/app/metrics/sql_summary.py backend/app/metrics/sql_indices.py backend/app/api/analytics.py backend/app/api/themes.py backend/tests/test_exclude_spam.py
git commit -m "feat(analytics): filtro globale exclude_spam (default on) su summary/indici/temi"
```

---

### Task 5: Temi — near-dedup campione + prompt severo

**Files:**
- Modify: `backend/app/ai/themes.py` (`sample_for_taxonomy` riga 48, `_build_prompt` riga 88)
- Test: `backend/tests/test_theme_sample_dedup.py` (nuovo)

**Interfaces:**
- Produces: `sample_for_taxonomy(rows, cap=400)` che colla testi (quasi) identici (un rappresentante per cluster). Firma invariata.

- [ ] **Step 1: Test** — `backend/tests/test_theme_sample_dedup.py`:
```python
from app.ai.themes import sample_for_taxonomy

def test_near_dedup_collapses_repeats():
    rows = [{"text": "Acquista ora con il 20% di sconto!!!", "reach": 5, "sentiment": 1.0}] * 50
    rows += [{"text": "che buona questa colazione", "reach": 5, "sentiment": 1.0}]
    out = sample_for_taxonomy(rows, cap=400)
    texts = [o["text"] for o in out]
    assert sum("sconto" in t.lower() for t in texts) == 1   # 50 copie → 1 rappresentante
    assert any("colazione" in t.lower() for t in texts)
```

- [ ] **Step 2: Run, expect FAIL** (50 copie presenti).

- [ ] **Step 3: near-dedup** — in `sample_for_taxonomy`, normalizzare e deduplicare prima del bucketing. Aggiungere helper:
```python
import re as _re
_NORM_RE = _re.compile(r"\s+")
_URL_RE = _re.compile(r"https?://\S+|@\w+")

def _norm_text(t: str) -> str:
    t = _URL_RE.sub("", (t or "").lower())
    return _NORM_RE.sub(" ", t).strip()
```
Nel corpo, mantenere il primo per testo-normalizzato:
```python
    seen: set[str] = set()
    deduped = []
    for r in rows:
        key = _norm_text(r.get("text") or "")
        if not key or key in seen:
            continue
        seen.add(key)
        deduped.append(r)
    rows = deduped
```
inserito in testa alla funzione (prima del bucketing per reach). I bucket e il resto restano invariati.

- [ ] **Step 4: prompt severo** — in `_build_prompt`, aggiungere alla stringa (prima di "Basati SOLO..."):
```python
            "IGNORA frasi promozionali/marketing ripetute (sconti, codici, call-to-action) e i claim "
            "pubblicitari: NON sono temi. Individua argomenti di DISCUSSIONE reale tra le persone. "
```

- [ ] **Step 5: Run, expect PASS** + full suite verde.

- [ ] **Step 6: Commit**
```bash
git add backend/app/ai/themes.py backend/tests/test_theme_sample_dedup.py
git commit -m "feat(temi): near-dedup del campione + prompt anti-promo"
```

---

### Task 6: Temi — flag diversità

**Files:**
- Modify: `backend/app/metrics/themes.py` (`_theme_metrics` riga 67)
- Test: `backend/tests/test_theme_diversity.py` (nuovo)

**Interfaces:**
- Consumes: `_theme_metrics(theme, theme_rows, classified)` (esistente).
- Produces: nel dict tema due chiavi nuove: `low_diversity: bool`, `diversity_reason: str` (vuota se non flaggato).

- [ ] **Step 1: Test** — `backend/tests/test_theme_diversity.py`:
```python
from app.metrics.themes import _theme_metrics

THEME = {"id": "t", "name": "T", "description": "", "keywords": ["x"]}

def test_low_diversity_flagged():
    rows = [{"text": "stessa frase promo", "author_handle": "brand", "reach": 1, "sentiment": 1.0}] * 30
    m = _theme_metrics(THEME, rows, classified=30)
    assert m["low_diversity"] is True
    assert m["diversity_reason"]

def test_high_diversity_not_flagged():
    rows = [{"text": f"discussione varia numero {i}", "author_handle": f"u{i}", "reach": 1, "sentiment": 0.0} for i in range(30)]
    m = _theme_metrics(THEME, rows, classified=30)
    assert m["low_diversity"] is False

def test_small_theme_exempt():
    rows = [{"text": "uguale", "author_handle": "a", "reach": 1, "sentiment": 1.0}] * 10  # volume<20
    m = _theme_metrics(THEME, rows, classified=10)
    assert m["low_diversity"] is False
```

- [ ] **Step 2: Run, expect FAIL** (KeyError low_diversity).

- [ ] **Step 3: Implementare** — in `_theme_metrics`, calcolare la diversità sui `theme_rows` e aggiungere le chiavi al dict ritornato:
```python
    vol = len(theme_rows)
    distinct_texts = len({(r.get("text") or "").strip().lower() for r in theme_rows})
    distinct_authors = len({(r.get("author_handle") or "") for r in theme_rows if r.get("author_handle")})
    low_div = False
    reason = ""
    if vol >= 20:
        tr = distinct_texts / vol
        ar = distinct_authors / vol if vol else 1.0
        if tr < 0.30 or ar < 0.20:
            low_div = True
            reason = "frasi ripetute" if tr < 0.30 else "pochi autori"
    # ... nel dict ritornato aggiungere:
    #   "low_diversity": low_div, "diversity_reason": reason,
```
Inserire le due chiavi nel dict che `_theme_metrics` ritorna (vicino a `reach_sum`).

- [ ] **Step 4: Run, expect PASS** + full suite verde.

- [ ] **Step 5: Commit**
```bash
git add backend/app/metrics/themes.py backend/tests/test_theme_diversity.py
git commit -m "feat(temi): flag diversita (ricorrenza/promo) per tema"
```

---

### Task 7: Aggregazioni summary — Influencer + Domini + Media (pure + SQL parità)

**Files:**
- Modify: `backend/app/metrics/insights.py` (nuove pure `top_influencers`, `domain_breakdown`, `media_type_breakdown`)
- Modify: `backend/app/metrics/sql_summary.py` (mirror SQL + inserimento nel payload `sql_summary`)
- Modify: `backend/app/api/analytics.py` (`_MENTION_COLUMNS`: +`influencer_score`, +`domain`)
- Test: `backend/tests/test_summary_enrichment.py` (nuovo)

**Interfaces:**
- Produces nel payload `sql_summary`: `top_influencers: list[{author_handle, influence, mentions, pos, neg, neu}]`, `domain_breakdown: list[{domain, volume}]`, `media_type_breakdown: list[{media_type, volume}]`.
- Pure: `top_influencers(rows, top_n=10)`, `domain_breakdown(rows, top_n=10)`, `media_type_breakdown(rows)`.

- [ ] **Step 1: Test parità** — `backend/tests/test_summary_enrichment.py` (oracolo pure su `_fetch_rows`):
```python
from datetime import datetime, timezone
from sqlalchemy.orm import sessionmaker
from app.models import Mention, Project
from app.metrics.sql_summary import sql_summary
from app.metrics.insights import top_influencers, domain_breakdown, media_type_breakdown
from app.metrics.indices import DEFAULT_INDEX_CONFIG
from app.api.analytics import _fetch_rows

def _seed(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="P", org_id=db_org_id); s.add(p); s.flush()
        s.add_all([
            Mention(project_id=p.id, author_handle="a", sentiment=1.0, influencer_score=80, domain="x.com", media_type="post", reach=1, published_at=datetime(2026,5,1,tzinfo=timezone.utc)),
            Mention(project_id=p.id, author_handle="a", sentiment=-1.0, influencer_score=60, domain="x.com", media_type="post", reach=1, published_at=datetime(2026,5,1,tzinfo=timezone.utc)),
            Mention(project_id=p.id, author_handle="b", sentiment=0.0, influencer_score=90, domain="y.com", media_type="news", reach=1, published_at=datetime(2026,5,1,tzinfo=timezone.utc)),
            Mention(project_id=p.id, author_handle="c", sentiment=0.0, influencer_score=None, domain=None, media_type=None, reach=1, published_at=datetime(2026,5,1,tzinfo=timezone.utc)),
        ]); s.commit(); return p.id

def test_summary_enrichment_parity(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    db = sessionmaker(bind=db_engine)()
    rows = _fetch_rows(db, pid, None, None, None)
    got = sql_summary(db, pid, None, None, None, DEFAULT_INDEX_CONFIG)
    assert got["top_influencers"] == top_influencers(rows)
    assert got["domain_breakdown"] == domain_breakdown(rows)
    assert got["media_type_breakdown"] == media_type_breakdown(rows)
    db.close()
```

- [ ] **Step 2: Run, expect FAIL** (KeyError).

- [ ] **Step 3: Pure** — in `insights.py` (mirroring `enriched_top_authors`, riga 87, per stile/tie-break):
```python
def top_influencers(rows, top_n: int = 10):
    by: dict[str, dict] = {}
    for r in rows:
        score = r.get("influencer_score")
        if score is None:
            continue
        h = r.get("author_handle") or "(sconosciuto)"
        a = by.setdefault(h, {"sum": 0.0, "n": 0, "mentions": 0, "pos": 0, "neg": 0, "neu": 0})
        a["sum"] += float(score); a["n"] += 1; a["mentions"] += 1
        b = _bucket_sentiment(r.get("sentiment"))
        a["pos" if b == "positive" else "neg" if b == "negative" else "neu"] += 1
    out = [{"author_handle": h, "influence": round(a["sum"]/a["n"], 1), "mentions": a["mentions"],
            "pos": a["pos"], "neg": a["neg"], "neu": a["neu"]} for h, a in by.items()]
    out.sort(key=lambda x: (-x["influence"], -x["mentions"], x["author_handle"]))
    return out[:top_n]

def domain_breakdown(rows, top_n: int = 10):
    c: dict[str, int] = {}
    for r in rows:
        d = (r.get("domain") or "").strip()
        if not d:
            continue
        c[d] = c.get(d, 0) + 1
    out = [{"domain": d, "volume": v} for d, v in c.items()]
    out.sort(key=lambda x: (-x["volume"], x["domain"]))
    return out[:top_n]

def media_type_breakdown(rows):
    c: dict[str, int] = {}
    for r in rows:
        mt = (r.get("media_type") or "(sconosciuto)").strip() or "(sconosciuto)"
        c[mt] = c.get(mt, 0) + 1
    out = [{"media_type": mt, "volume": v} for mt, v in c.items()]
    out.sort(key=lambda x: (-x["volume"], x["media_type"]))
    return out
```
Import `_bucket_sentiment` (già usato in insights.py).

- [ ] **Step 4: SQL mirror** — in `sql_summary.py`, aggiungere query GROUP BY (AVG(influencer_score) per autore con `influencer_score IS NOT NULL`; COUNT per domain non-vuoto; COUNT per media_type con coalesce a `(sconosciuto)`), formattare in Python con **stessi round/tie-break** delle pure, e inserire le 3 chiavi nel dict ritornato da `sql_summary`. Aggiungere `"influencer_score"` e `"domain"` a `_MENTION_COLUMNS` (così le pure ricevono i campi). Riusare `_summary_where`. Seguire il pattern di `enriched_top_authors` SQL già presente (sql_summary.py ~riga 180-220).

- [ ] **Step 5: Run, expect PASS** (parità) + full suite verde.

- [ ] **Step 6: Commit**
```bash
git add backend/app/metrics/insights.py backend/app/metrics/sql_summary.py backend/app/api/analytics.py backend/tests/test_summary_enrichment.py
git commit -m "feat(analytics): top_influencers + domain/media breakdown nel summary (pure+SQL parita)"
```

---

### Task 8: Frontend — toggle exclude_spam + pannelli Influencer e Domini/Media

**Files:**
- Modify: `frontend/src/api.ts` (`AnalyticsFilters` + `qs` + tipi `AnalyticsSummary`)
- Modify: `frontend/src/App.tsx` (stato filtro), `frontend/src/components/dashboard/Filters.tsx` (toggle)
- Create: `frontend/src/components/dashboard/TopInfluencers.tsx`, `frontend/src/components/dashboard/DomainMediaPanel.tsx`
- Modify: `frontend/src/components/dashboard/Dashboard.tsx` (montaggio pannelli)
- Test: `frontend/src/api.test.ts` (exclude_spam nel qs)

**Interfaces:**
- Consumes: payload summary con `top_influencers`/`domain_breakdown`/`media_type_breakdown` (Task 7), endpoint con `exclude_spam` (Task 4).
- Produces: `AnalyticsFilters.exclude_spam?: boolean`; `qs` serializza `exclude_spam=false` quando esplicitamente disattivato; componenti `TopInfluencers`, `DomainMediaPanel`.

- [ ] **Step 1: Test api** — in `api.test.ts` aggiungere:
```typescript
test("getAnalyticsSummary includes exclude_spam=false when disabled", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify({}), { status: 200, headers: { "Content-Type": "application/json" } }));
  await getAnalyticsSummary(1, { exclude_spam: false });
  expect(spy.mock.calls[0][0]).toContain("exclude_spam=false");
});
```

- [ ] **Step 2: api.ts** — in `AnalyticsFilters` aggiungere `exclude_spam?: boolean`; in `qs(...)` aggiungere `if (filters.exclude_spam === false) p.set("exclude_spam", "false");` (default true lato backend → si serializza solo il false). Aggiungere ai tipi `AnalyticsSummary` i campi `top_influencers`, `domain_breakdown`, `media_type_breakdown` con le interfacce relative.

- [ ] **Step 3: Toggle** — in `Filters.tsx` un checkbox/Switch "Escludi spam" legato a `filters.exclude_spam ?? true`; in `App.tsx` lo stato `filters` parte con `{}` (backend default true) e il toggle setta `exclude_spam:false/true`.

- [ ] **Step 4: Pannelli** — `TopInfluencers.tsx` (tabella: autore, influence, menzioni, mini-split sentiment — mirror `TopAuthorsTable`) e `DomainMediaPanel.tsx` (lista top domini + barre media_type — mirror `ChannelList`). Montati in `Dashboard.tsx` nella griglia esistente.

- [ ] **Step 5: Run** — `cd frontend && npx vitest run && npm run build` verde.

- [ ] **Step 6: Commit**
```bash
git add frontend/src/
git commit -m "feat(ui): toggle escludi-spam + pannelli Influencer e Domini/Media"
```

---

### Task 9: Frontend — sentiment wave + bubble temi + UI diversità

**Files:**
- Modify: `frontend/src/components/dashboard/SentimentOverTime.tsx` (linee → area impilata)
- Create: `frontend/src/components/themes/ThemeBubble.tsx`
- Modify: `frontend/src/components/themes/{ThemeCard,ThemesPanel}.tsx` (badge + ordine), `frontend/src/api.ts` (tipo `Theme` + `low_diversity`/`diversity_reason`)
- Test: `frontend/src/api.test.ts`/component test + build

**Interfaces:**
- Consumes: `sentiment_over_time` (esistente), `Theme.low_diversity`/`diversity_reason` (Task 6), themes list.
- Produces: `SentimentOverTime` come `AreaChart` stacked; `ThemeBubble` (ScatterChart volume×sentiment×reach); ThemeCard con badge "⚠ ricorrenza/promo"; ThemesPanel ordina i `low_diversity` in fondo.

- [ ] **Step 1: api.ts** — aggiungere a `interface Theme` (api.ts ~riga 321): `low_diversity: boolean; diversity_reason: string;`.

- [ ] **Step 2: Sentiment wave** — in `SentimentOverTime.tsx` sostituire le `<Line>` con `<Area stackId="1">` (pos verde / neu grigio / neg rosso, colori `--pos/--neu/--neg`) in un `AreaChart`. Dati invariati (`sentiment_over_time`).

- [ ] **Step 3: ThemeBubble** — `ThemeBubble.tsx`: Recharts `ScatterChart` con X=volume, Y=sentiment_score, `ZAxis` range su reach_sum; tooltip nome tema. Montato nella sezione Temi (o Dashboard).

- [ ] **Step 4: UI diversità** — in `ThemeCard.tsx` se `theme.low_diversity` mostrare un badge "⚠ ricorrenza/promo" (title=`diversity_reason`) + classe attenuata (`opacity-70`); in `ThemesPanel.tsx` ordinare la lista con i `low_diversity` in fondo (stable sort: `[...themes].sort((a,b)=> Number(a.low_diversity)-Number(b.low_diversity))`).

- [ ] **Step 5: Run** — `cd frontend && npx vitest run && npm run build` verde.

- [ ] **Step 6: Commit**
```bash
git add frontend/src/
git commit -m "feat(ui): sentiment wave + bubble temi + badge diversita temi"
```

---

## Self-Review (compilata)
**Spec coverage:** §1 data layer → Task 1-3; §2 spam globale → Task 4 (+toggle UI Task 8); §3 qualità temi → Task 5 (near-dedup+prompt) + Task 6 (diversità) + UI Task 9; §4 pannelli → Task 7 (backend) + Task 8 (UI); §5 grafici → Task 9; §6 testing → ogni task ha test (parità dove serve). Rimandati (geo/demografia/scatter/reach/PPTX/owned-earned) NON in nessun task ✓.

**Placeholder scan:** i pezzi frontend (JSX completo dei componenti) sono dati come **contratto + codice chiave + mirror di componenti esistenti** (TopAuthorsTable/ChannelList/SentimentOverTime), non trascritti carattere-per-carattere — coerente con la prassi del progetto; i pezzi backend critici (coerce bool, backfill, _summary_where, near-dedup, flag diversità, pure aggregations) hanno codice completo. Il mirror SQL del Task 7 è descritto come "stesso round/tie-break delle pure" con riferimento al pattern `enriched_top_authors` esistente (l'oracolo del test garantisce la parità).

**Type consistency:** `exclude_spam` (bool, default true) coerente backend↔frontend; payload keys `top_influencers`/`domain_breakdown`/`media_type_breakdown` coerenti Task 7↔8; `low_diversity`/`diversity_reason` coerenti Task 6↔9; `spam`/`influencer_score`/`domain` aggiunti a `_MENTION_COLUMNS` dove le pure li consumano (Task 4 aggiunge spam, Task 7 aggiunge influencer_score+domain).

**Rischio #1:** parità pure/SQL del Task 7 (Influencer/Domini/Media) — l'oracolo non-tautologico (pure su `_fetch_rows`) la garantisce; attenzione a round(influence,1) e tie-break identici tra pure e SQL.
**Nota:** Task 4 e 7 toccano entrambi `_MENTION_COLUMNS` e `sql_summary` — se eseguiti da implementer diversi, il secondo deve preservare le modifiche del primo (merge, non sovrascrittura).

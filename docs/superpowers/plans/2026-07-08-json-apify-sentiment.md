# Sorgenti JSON Apify + Arricchimento Sentiment — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Caricare file JSON/NDJSON di Apify (TikTok/LinkedIn) nel motore ingest esistente e calcolare il sentiment mancante con un job LLM in background attivato da un bottone.

**Architecture:** Il JSON diventa un nuovo `file_format` in `_stage_one`/`read_dataframe` che, via flatten puro, produce un DataFrame che percorre la pipeline mapping/normalize INVARIATA (più alias, un'esenzione alla demotion per coperture complementari e un fallback canale-da-URL). Il sentiment è un modulo AI col pattern `peak_summary` (Protocol/LiteLLM/Fake/DI) + un job thread per-progetto con registro in-memory e 2 endpoint.

**Tech Stack:** FastAPI, Polars, LiteLLM (via `complete()` esistente), React+TS.

## Global Constraints

- **NESSUNA migrazione** (nessun cambio schema DB).
- Pipeline ingest esistente INTATTA salvo i punti elencati; ogni ramo/kwarg nuovo è additivo.
- Il sample di copertura del mapping è `df.head(5).to_dicts()` (5 righe): l'esenzione complementare lavora su quello.
- Righe target sentiment: `sentiment IS NULL AND text IS NOT NULL AND spam IS NOT TRUE AND is_duplicate IS NOT TRUE`.
- A fine job sentiment: `graph_cache.panels.clear()`, `graph_cache.brand_ids.clear()`, `graph_cache.clear()`.
- SMOKE POSTGRES obbligatorio (container throwaway `ri-citest-db` :5544, `postgresql+psycopg://postgres:pg@localhost:5544/citest`, attesa `pg_isready` in loop; MAI il DB reale).
- SMOKE FINALE coi FILE REALI `~/Downloads/Intelligence/dataset_tiktok-scraper_*.json` e `dataset_linkedin-profile-posts_*.json` (fase finishing; i sintetici non bastano per i parser).
- Frontend: NIENTE component-test (no jsdom) — solo vitest su funzioni pure/api + `npm run build`.
- Commit con DUE `-m`; trailer ESATTO: `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.
- Test backend: `cd backend && python -m pytest` (SQLite in-memory).

---

### Task 1: Extract JSON/NDJSON + flatten puro

**Files:**
- Create: `backend/app/ingest/jsonsrc.py`
- Modify: `backend/app/ingest/extract.py` (costanti :12-13; `_stage_one` :84-103 — ramo json tra la scrittura su disco :88 e il check `_DELIMITED` :91; `read_dataframe` :135 — ramo json)
- Test: `backend/tests/test_jsonsrc.py`

**Interfaces:**
- Consumes: `ExtractedFile` (dataclass extract.py:16-23, campo `warnings: list[str]`), `_clean_header_names(cells: list) -> list[str]` (extract.py:58).
- Produces (Task 2 li usa): `file_format == "json"` come nuovo formato; `jsonsrc.parse_json_records(text: str) -> tuple[list[dict], list[str]]` (records, warnings); `jsonsrc.flatten_json_records(records: list[dict]) -> pl.DataFrame` (tutte le colonne Utf8, valori stringificati, None preservati).

- [ ] **Step 1.1: Test RED** — scrivi `backend/tests/test_jsonsrc.py`:

```python
"""Flatten/parse dei JSON Apify: dot-notation, unione chiavi, liste, NDJSON."""
import json

import pytest

from app.ingest.jsonsrc import flatten_json_records, parse_json_records


def test_flatten_dot_notation_and_key_union():
    records = [
        {"id": 1, "authorMeta": {"name": "u1", "fans": 10}, "searchQuery": "#x"},
        {"id": 2, "authorMeta": {"name": "u2", "fans": 20}, "input": "#y"},
    ]
    df = flatten_json_records(records)
    assert set(df.columns) >= {"id", "authorMeta.name", "authorMeta.fans", "searchQuery", "input"}
    rows = df.to_dicts()
    assert rows[0]["searchQuery"] == "#x" and rows[0]["input"] is None      # unione chiavi
    assert rows[1]["input"] == "#y" and rows[1]["searchQuery"] is None
    assert rows[1]["authorMeta.fans"] == "20"                               # stringificato


def test_flatten_lists():
    records = [{
        "mentions": ["@a", "@b"],
        "hashtags": [{"name": "adm"}, {"name": ""}, {"name": "dogane"}],
        "subtitleLinks": [{"language": "it", "downloadLink": "http://x"}],
    }]
    row = flatten_json_records(records).to_dicts()[0]
    assert row["mentions"] == "@a, @b"                    # lista di scalari
    assert row["hashtags"] == "adm, dogane"               # dict con name, vuoti saltati
    assert json.loads(row["subtitleLinks"]) == [{"language": "it", "downloadLink": "http://x"}]  # json.dumps


def test_flatten_scalars_stringified_none_kept():
    row = flatten_json_records([{"a": True, "b": 3.5, "c": None, "d": "x"}]).to_dicts()[0]
    assert row["a"] == "True" and row["b"] == "3.5" and row["c"] is None and row["d"] == "x"


def test_parse_array_and_ndjson():
    recs, warns = parse_json_records('[{"a": 1}, {"a": 2}]')
    assert len(recs) == 2 and warns == []
    recs, warns = parse_json_records('{"a": 1}\n\n{"a": 2}\n')
    assert len(recs) == 2 and warns == []


def test_parse_skips_non_dict_records_with_warning():
    recs, warns = parse_json_records('[{"a": 1}, 42, "x"]')
    assert len(recs) == 1 and len(warns) == 1


def test_parse_empty_or_invalid_raises():
    with pytest.raises(ValueError):
        parse_json_records("[]")
    with pytest.raises(ValueError):
        parse_json_records("not json at all")


def test_stage_one_detects_json(tmp_path):
    from app.ingest.extract import _stage_one
    ef = _stage_one("dataset.json", b'[{"a": 1}]', tmp_path)
    assert ef is not None and ef.file_format == "json"
    ef2 = _stage_one("data.csv", b'  [{"a": 1}]', tmp_path)   # contenuto json, estensione csv
    assert ef2 is not None and ef2.file_format == "json"
    ef3 = _stage_one("plain.csv", b"a,b\n1,2\n", tmp_path)    # csv vero → invariato
    assert ef3 is not None and ef3.file_format == "csv"


def test_read_dataframe_json_roundtrip(tmp_path):
    from app.ingest.extract import _stage_one, read_dataframe
    payload = json.dumps([{"text": "ciao", "authorMeta": {"name": "u"}},
                          {"text": "mondo", "authorMeta": {"name": "v"}}]).encode()
    ef = _stage_one("d.json", payload, tmp_path)
    df = read_dataframe(ef)
    assert df.height == 2 and "authorMeta.name" in df.columns
```

- [ ] **Step 1.2: Run RED** — `cd backend && python -m pytest tests/test_jsonsrc.py -x -q` → FAIL `ModuleNotFoundError: app.ingest.jsonsrc`.

- [ ] **Step 1.3: Implementa `backend/app/ingest/jsonsrc.py`**:

```python
"""Parsing e flatten dei file JSON/NDJSON (export Apify e simili).

Regole (dai file reali TikTok/LinkedIn):
- unione delle chiavi su TUTTI i record (schema drift nello stesso file);
- dict annidati -> dot-notation; liste di scalari -> join ", ";
- liste di dict tutte con "name" -> join dei name non vuoti; altre -> json.dumps;
- tutti i valori stringificati (None preservato) -> DataFrame interamente Utf8,
  cosi' Polars non inciampa sui tipi misti e coerce_value fa il resto.
"""
import json

import polars as pl


def parse_json_records(text: str) -> tuple[list[dict], list[str]]:
    """Array JSON o NDJSON -> (records dict, warnings). ValueError se vuoto/illeggibile."""
    warnings: list[str] = []
    stripped = text.strip()
    items: list = []
    try:
        parsed = json.loads(stripped)
        items = parsed if isinstance(parsed, list) else [parsed]
    except json.JSONDecodeError:
        for line in stripped.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                items.append(json.loads(line))
            except json.JSONDecodeError:
                raise ValueError("Contenuto JSON non riconosciuto (né array né NDJSON)")
    records = [r for r in items if isinstance(r, dict)]
    skipped = len(items) - len(records)
    if skipped:
        warnings.append(f"{skipped} record non-oggetto saltati")
    if not records:
        raise ValueError("Nessun record JSON nel file")
    return records, warnings


def _flatten_value(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, dict):  # gestito da _flatten_record, difensivo
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if isinstance(value, list):
        if all(isinstance(x, dict) for x in value) and value and all("name" in x for x in value):
            names = [str(x["name"]).strip() for x in value if str(x.get("name") or "").strip()]
            return ", ".join(names) if names else None
        if all(not isinstance(x, (dict, list)) for x in value):
            return ", ".join(str(x) for x in value if x is not None)
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return str(value)


def _flatten_record(record: dict, prefix: str = "") -> dict[str, str | None]:
    out: dict[str, str | None] = {}
    for key, value in record.items():
        name = f"{prefix}{key}"
        if isinstance(value, dict):
            out.update(_flatten_record(value, prefix=f"{name}."))
        else:
            out[name] = _flatten_value(value)
    return out


def flatten_json_records(records: list[dict]) -> pl.DataFrame:
    flat = [_flatten_record(r) for r in records]
    columns: list[str] = []
    for row in flat:  # unione chiavi, ordine di prima apparizione
        for k in row:
            if k not in columns:
                columns.append(k)
    data = [{c: row.get(c) for c in columns} for row in flat]
    return pl.DataFrame(data, schema={c: pl.Utf8 for c in columns})
```

- [ ] **Step 1.4: Modifica `backend/app/ingest/extract.py`** —
  1. accanto a `_DELIMITED`/`_EXCEL` (righe 12-13) aggiungi `_JSON = {".json", ".ndjson"}`;
  2. helper accanto a `_looks_like_xlsx`:

```python
def _looks_like_json(data: bytes) -> bool:
    head = data[:256].lstrip(b"\xef\xbb\xbf \t\r\n")
    return head[:1] in (b"[", b"{")
```

  3. in `_stage_one`, DOPO il ramo "estensione delimited ma contenuto Excel" (riga 96) e PRIMA di `if ext in _DELIMITED:` (riga 97):

```python
    if ext in _JSON or _looks_like_json(data):
        warns = [] if ext in _JSON else [f"Estensione {ext or '(nessuna)'} ma contenuto JSON: letto come json"]
        return ExtractedFile(base, "json", "utf-8", None, str(target), warnings=warns)
```

  (così anche un file senza estensione riconosciuta ma con contenuto JSON viene accettato invece di cadere nel `return None`.)
  4. in `read_dataframe` (riga 135), PRIMA del ramo xlsx/csv:

```python
    if ef.file_format == "json":
        from app.ingest.jsonsrc import flatten_json_records, parse_json_records
        text = Path(ef.staging_path).read_bytes().decode("utf-8-sig", errors="replace")
        records, warns = parse_json_records(text)   # ValueError -> gestito dal chiamante come oggi
        ef.warnings.extend(warns)
        df = flatten_json_records(records)
        df.columns = _clean_header_names(list(df.columns))
        return df
```

- [ ] **Step 1.5: Run GREEN** — `python -m pytest tests/test_jsonsrc.py -q` → tutti PASS.

- [ ] **Step 1.6: Suite intera** — `python -m pytest -q` → verde (ingest esistente intatto: nessun test csv/xlsx deve cambiare).

- [ ] **Step 1.7: Commit**

```bash
git add backend/app/ingest/jsonsrc.py backend/app/ingest/extract.py backend/tests/test_jsonsrc.py
git commit -m "feat(ingest): sorgenti JSON/NDJSON con flatten dot-notation (export Apify)" -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

### Task 2: Alias TikTok/LinkedIn + esenzione demotion complementare + canale da URL

**Files:**
- Modify: `backend/app/ingest/mapping.py` (FIELD_ALIASES :17-54; `_demote_duplicate_candidates` :120-151)
- Modify: `backend/app/ingest/normalize.py` (nuova `channel_from_url` + hook nel loop di `normalize_dataframe` tra riga 173 e 174)
- Test: `backend/tests/test_json_mapping.py`

**Interfaces:**
- Consumes: `flatten_json_records`/`parse_json_records` (Task 1); `propose_mapping` e `_column_coverage` esistenti; skip-empty-overwrite di `normalize_dataframe` (normalize.py:170-173).
- Produces: alias nuovi in FIELD_ALIASES; `channel_from_url(url: str | None) -> str | None` esportata da `app.ingest.normalize`; comportamento demotion: coperture complementari → nessuna demotion.

- [ ] **Step 2.1: Test RED** — scrivi `backend/tests/test_json_mapping.py`:

```python
"""Alias Apify, esenzione demotion complementare, canale da URL."""
import polars as pl

from app.ingest.jsonsrc import flatten_json_records
from app.ingest.mapping import propose_mapping
from app.ingest.normalize import channel_from_url, normalize_dataframe

TIKTOK = [
    {"text": "post uno", "createTimeISO": "2026-06-22T16:22:04.000Z",
     "authorMeta": {"name": "user1", "nickName": "User One", "fans": 100},
     "diggCount": 5, "commentCount": 1, "shareCount": 2, "playCount": 50,
     "webVideoUrl": "https://www.tiktok.com/@user1/video/1", "textLanguage": "it"},
    {"text": "post due", "createTimeISO": "2026-06-23T10:00:00.000Z",
     "authorMeta": {"name": "user2", "nickName": "User Two", "fans": 200},
     "diggCount": 8, "commentCount": 0, "shareCount": 1, "playCount": 80,
     "webVideoUrl": "https://www.tiktok.com/@user2/video/2", "textLanguage": "it"},
]
LINKEDIN = [
    {"type": "post", "content": "post aziendale",
     "author": {"name": "Azienda", "universalName": "azienda-x"},
     "postedAt": {"date": "2026-07-04T10:00:06.000Z"},
     "engagement": {"likes": 29, "comments": 0, "shares": 3},
     "linkedinUrl": "https://www.linkedin.com/posts/azienda-x_1"},
    {"type": "comment", "commentary": "bel post!",
     "actor": {"name": "Mario Rossi"}, "createdAt": "2026-07-05T09:00:00.000Z",
     "engagement": {"likes": 1, "comments": 0, "shares": 0},
     "linkedinUrl": "https://www.linkedin.com/feed/update/2"},
    {"type": "post", "content": "altro post",
     "author": {"name": "Azienda", "universalName": "azienda-x"},
     "postedAt": {"date": "2026-07-06T10:00:00.000Z"},
     "engagement": {"likes": 10, "comments": 1, "shares": 0},
     "linkedinUrl": "https://www.linkedin.com/posts/azienda-x_3"},
    {"type": "comment", "commentary": "non sono d'accordo",
     "actor": {"name": "Luca Bianchi"}, "createdAt": "2026-07-06T11:00:00.000Z",
     "engagement": {"likes": 0, "comments": 0, "shares": 0},
     "linkedinUrl": "https://www.linkedin.com/feed/update/4"},
]


def _proposals(records):
    df = flatten_json_records(records)
    sample = df.head(5).to_dicts()
    return df, propose_mapping(list(df.columns), sample, template=None, suggester=None), sample


def test_tiktok_aliases_cover_key_fields():
    _, result, _ = _proposals(TIKTOK)
    mapped = {p.canonical_field for p in result.proposals if p.canonical_field}
    assert {"text", "published_at", "author_handle", "author_followers",
            "likes", "comments", "shares", "views", "url", "language"} <= mapped


def test_linkedin_complementary_columns_both_mapped():
    _, result, _ = _proposals(LINKEDIN)
    text_cols = [p.column for p in result.proposals if p.canonical_field == "text"]
    date_cols = [p.column for p in result.proposals if p.canonical_field == "published_at"]
    assert set(text_cols) == {"content", "commentary"}          # NESSUNA demotion
    assert set(date_cols) == {"postedAt.date", "createdAt"}


def test_overlapping_columns_still_demoted():
    # due colonne piene sulle STESSE righe -> demotion invariata (pin template-avvelenati)
    df = pl.DataFrame({"Message": ["a", "b", "c"], "Full Text": ["a lungo", "b lungo", "c lungo"]})
    sample = df.head(5).to_dicts()
    result = propose_mapping(["Message", "Full Text"], sample, template=None, suggester=None)
    text_cols = [p.column for p in result.proposals if p.canonical_field == "text"]
    demoted = [p.column for p in result.proposals if p.source == "demoted"]
    assert len(text_cols) == 1 and len(demoted) == 1


def test_linkedin_normalize_merges_post_and_comment_rows():
    df, result, _ = _proposals(LINKEDIN)
    mapping = {p.column: p.canonical_field for p in result.proposals if p.canonical_field}
    rows, _errors = normalize_dataframe(df, mapping)
    texts = [r.get("text") for r in rows]
    assert texts == ["post aziendale", "bel post!", "altro post", "non sono d'accordo"]
    assert all(r.get("published_at") is not None for r in rows)


def test_channel_from_url():
    assert channel_from_url("https://www.tiktok.com/@u/video/1") == "TikTok"
    assert channel_from_url("https://www.linkedin.com/posts/x") == "LinkedIn"
    assert channel_from_url("https://x.com/u/status/1") == "Twitter"
    assert channel_from_url("https://youtu.be/abc") == "YouTube"
    assert channel_from_url("https://example.com/p") is None
    assert channel_from_url(None) is None


def test_channel_fallback_in_normalize():
    df, result, _ = _proposals(TIKTOK)
    mapping = {p.column: p.canonical_field for p in result.proposals if p.canonical_field}
    rows, _errors = normalize_dataframe(df, mapping)
    assert all(r.get("channel") == "TikTok" for r in rows)      # dedotto dall'url
    # channel già pieno -> intatto
    df2 = pl.DataFrame({"Message": ["ciao"], "Channel": ["Instagram"],
                        "Url": ["https://www.tiktok.com/@u/video/9"]})
    rows2, _ = normalize_dataframe(df2, {"Message": "text", "Channel": "channel", "Url": "url"})
    assert rows2[0]["channel"] == "Instagram"
```

NB per l'implementer: verifica la firma REALE di `propose_mapping` e di `normalize_dataframe` (posizionali/kw, tipo di ritorno `MappingResult`/tuple) e adatta le chiamate del test mantenendo IDENTICI gli assert.

- [ ] **Step 2.2: Run RED** — `python -m pytest tests/test_json_mapping.py -x -q` → FAIL (alias assenti / `channel_from_url` inesistente / demotion su content+commentary).

- [ ] **Step 2.3: Alias in FIELD_ALIASES** (mapping.py:17-54) — aggiungi alle voci esistenti (tutti lowercase):
  - `published_at`: `createtimeiso`, `postedat.date`, `createdat`
  - `author_handle`: `authormeta.name`, `author.universalname`
  - `author_name`: `authormeta.nickname`, `author.name`, `actor.name`
  - `author_followers`: `authormeta.fans`
  - `likes`: `diggcount`, `engagement.likes`
  - `comments`: `commentcount`, `engagement.comments`
  - `shares`: `sharecount`, `engagement.shares`
  - `views`: `playcount`
  - `url`: `webvideourl`, `linkedinurl`
  - `language`: `textlanguage`
  - `text`: `content`, `commentary`
  - `post_type`: `type`

- [ ] **Step 2.4: Esenzione complementare in `_demote_duplicate_candidates`** — dentro il ramo else (nessun template), PRIMA del ranking:

```python
def _filled_row_indices(column: str, sample_rows: list[dict]) -> set[int]:
    # STESSO criterio di "pieno" usato da _column_coverage (allineati a vista)
    return {i for i, row in enumerate(sample_rows)
            if str(row.get(column) or "").strip() != ""}
```

e nel loop per-campo:

```python
        else:
            masks = [_filled_row_indices(p.column, sample_rows) for _, p in cands]
            min_cov = min(len(m) for m in masks)
            threshold = max(0, int(min_cov * 0.05))
            complementary = all(
                len(masks[i] & masks[j]) <= threshold
                for i in range(len(masks)) for j in range(i + 1, len(masks))
            )
            if complementary:
                continue  # coperture complementari: multi-mapping legittimo (post+commenti LinkedIn)
            ranked = sorted(...)   # invariato
            losers = [p for _, p in ranked[1:]]
```

Aggiorna la docstring della funzione con la nuova regola.

- [ ] **Step 2.5: `channel_from_url` in normalize.py** —

```python
_CHANNEL_DOMAINS = {
    "tiktok.com": "TikTok", "linkedin.com": "LinkedIn", "instagram.com": "Instagram",
    "facebook.com": "Facebook", "twitter.com": "Twitter", "x.com": "Twitter",
    "youtube.com": "YouTube", "youtu.be": "YouTube", "reddit.com": "Reddit",
}


def channel_from_url(url: str | None) -> str | None:
    """Canale dedotto dal dominio dell'url (fallback quando la sorgente non ha la colonna)."""
    if not url:
        return None
    from urllib.parse import urlparse
    netloc = (urlparse(str(url).strip()).netloc or "").lower().split(":")[0]
    for domain, channel in _CHANNEL_DOMAINS.items():
        if netloc == domain or netloc.endswith("." + domain):
            return channel
    return None
```

Hook in `normalize_dataframe`, dopo il loop del mapping (riga 173) e PRIMA di `record["post_type"] = classify_post_type(...)` (riga 174):

```python
        if not record.get("channel") and record.get("url"):
            record["channel"] = channel_from_url(record.get("url"))
```

- [ ] **Step 2.6: Run GREEN** — `python -m pytest tests/test_json_mapping.py -q` → PASS.

- [ ] **Step 2.7: Suite intera** — `python -m pytest -q` → verde. ATTENZIONE ai test mapping esistenti (demotion "poste"/Full Text, template avvelenati): devono restare verdi IDENTICI.

- [ ] **Step 2.8: Commit**

```bash
git add backend/app/ingest/mapping.py backend/app/ingest/normalize.py backend/tests/test_json_mapping.py
git commit -m "feat(ingest): alias Apify TikTok/LinkedIn, multi-mapping complementare, canale da URL" -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

### Task 3: Sentiment backend (scorer + job + endpoint)

**Files:**
- Create: `backend/app/ai/sentiment.py`
- Create: `backend/app/api/sentiment.py`
- Modify: `backend/app/main.py` (include_router, dopo `ask.router` :30-40)
- Modify: `backend/tests/conftest.py` (override DI del Fake, accanto agli altri :75-82)
- Test: `backend/tests/test_sentiment_enrich.py`

**Interfaces:**
- Consumes: `complete(messages, *, model=None, db=None, org_id=None, ...)` (llm.py:11-19); `_require_project` (`from app.api.analytics import _require_project`); `get_current_user, AuthCtx` (`from app.api.deps import ...`); `graph_cache.panels.clear()/brand_ids.clear()/clear()`; `Mention.sentiment` (Float nullable).
- Produces: `app.ai.sentiment.SentimentScorer` Protocol con `score(texts: list[str], *, model=None, db=None, org_id=None) -> list[float] | None`; `FakeSentimentScorer(value: float = 0.5, fail: bool = False)`; `get_sentiment_scorer()`; endpoint `POST /projects/{id}/sentiment/enrich` (202 `{"total": n}` / 409) e `GET /projects/{id}/sentiment/enrich/status` (`{"status": "idle|running|done|error", "total", "done", "failed", "remaining"}`); Task 4 consuma questi 2 endpoint.

- [ ] **Step 3.1: Test RED** — scrivi `backend/tests/test_sentiment_enrich.py`:

```python
"""Job arricchimento sentiment: target, scrittura, status, 409, batch falliti, cache clear."""
from datetime import datetime, timezone

from sqlalchemy import func
from sqlalchemy.orm import sessionmaker

from app.ai.sentiment import FakeSentimentScorer, LiteLLMSentimentScorer
from app.api import sentiment as sentiment_api
from app.models.mention import Mention
from app.models.project import Project


def _seed(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="SentP", org_id=db_org_id)
        s.add(p); s.flush()
        base = dict(project_id=p.id, channel="tiktok",
                    published_at=datetime(2026, 7, 1, tzinfo=timezone.utc))
        s.add(Mention(**base, text="senza sentiment 1"))
        s.add(Mention(**base, text="senza sentiment 2"))
        s.add(Mention(**base, text="gia' valorizzata", sentiment=0.9))
        s.add(Mention(**base, text="spam qui", spam=True))
        s.add(Mention(**base, text="doppione", is_duplicate=True))
        s.add(Mention(**base, text=None))
        s.commit()
        return p.id


def _run_inline(monkeypatch, db_engine):
    # seam: thread inline + session factory del test engine
    monkeypatch.setattr(sentiment_api, "_spawn", lambda target: target())
    monkeypatch.setattr(sentiment_api, "_SESSION_FACTORY", sessionmaker(bind=db_engine))


def test_enrich_targets_and_writes(client, db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id)
    _run_inline(monkeypatch, db_engine)
    st = client.get(f"/projects/{pid}/sentiment/enrich/status").json()
    assert st["status"] == "idle" and st["remaining"] == 2
    resp = client.post(f"/projects/{pid}/sentiment/enrich")
    assert resp.status_code == 202 and resp.json()["total"] == 2
    st = client.get(f"/projects/{pid}/sentiment/enrich/status").json()
    assert st["status"] == "done" and st["done"] == 2 and st["failed"] == 0 and st["remaining"] == 0
    S = sessionmaker(bind=db_engine)
    with S() as s:
        # restano NULL: spam, duplicato e la riga con text NULL (3); la gia' valorizzata resta 0.9
        assert s.query(func.count(Mention.id)).filter(
            Mention.project_id == pid, Mention.sentiment.is_(None)).scalar() == 3
        vals = {m.text: m.sentiment for m in s.query(Mention).filter(Mention.project_id == pid)}
        assert vals["senza sentiment 1"] == 0.5 and vals["senza sentiment 2"] == 0.5
        assert vals["gia' valorizzata"] == 0.9
        assert vals["spam qui"] is None and vals["doppione"] is None


def test_double_start_409(client, db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id)
    monkeypatch.setattr(sentiment_api, "_SESSION_FACTORY", sessionmaker(bind=db_engine))
    monkeypatch.setattr(sentiment_api, "_spawn", lambda target: None)  # job resta "running"
    assert client.post(f"/projects/{pid}/sentiment/enrich").status_code == 202
    assert client.post(f"/projects/{pid}/sentiment/enrich").status_code == 409


def test_failed_batch_rows_stay_null(client, db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id)
    _run_inline(monkeypatch, db_engine)
    from app.ai.sentiment import get_sentiment_scorer
    from app.main import app
    app.dependency_overrides[get_sentiment_scorer] = lambda: FakeSentimentScorer(fail=True)
    try:
        client.post(f"/projects/{pid}/sentiment/enrich")
        st = client.get(f"/projects/{pid}/sentiment/enrich/status").json()
        assert st["failed"] == 2 and st["done"] == 0 and st["remaining"] == 2
    finally:
        app.dependency_overrides.pop(get_sentiment_scorer, None)


def test_cache_cleared_after_job(client, db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id)
    _run_inline(monkeypatch, db_engine)
    from app.metrics import graph_cache
    graph_cache.panels.put(("k",), {"v": 1})
    client.post(f"/projects/{pid}/sentiment/enrich")
    assert graph_cache.panels.get(("k",)) is None


def test_litellm_parse_defensive():
    p = LiteLLMSentimentScorer._parse
    assert p('[0.5, -0.3]', 2) == [0.5, -0.3]
    assert p('testo prima [0.1, 0.2] dopo', 2) == [0.1, 0.2]
    assert p('[2.0, -5]', 2) == [1.0, -1.0]          # clamp
    assert p('[0.5]', 2) is None                       # lunghezza sbagliata
    assert p('[0.5, "x"]', 2) is None                  # non numerico
    assert p('niente array', 2) is None
```

- [ ] **Step 3.2: Run RED** — `python -m pytest tests/test_sentiment_enrich.py -x -q` → FAIL import.

- [ ] **Step 3.3: Implementa `backend/app/ai/sentiment.py`** (pattern peak_summary.py):

```python
"""Scoring del sentiment via LLM per le righe che ne sono prive (import Apify & co.)."""
import json
import re
from typing import Protocol

from app.ingest.ai.llm import complete

_MAX_TEXT_CHARS = 300


class SentimentScorer(Protocol):
    def score(self, texts: list[str], *, model: str | None = None,
              db=None, org_id=None) -> list[float] | None: ...


def _build_messages(texts: list[str]) -> list[dict]:
    numbered = "\n".join(f"{i + 1}. {t[:_MAX_TEXT_CHARS]}" for i, t in enumerate(texts))
    system = ("Sei un analista di social listening. Per OGNI testo assegna un punteggio di "
              "sentiment da -1.0 (molto negativo) a 1.0 (molto positivo), 0 se neutro. "
              f"Rispondi SOLO con un array JSON di {len(texts)} numeri, nell'ordine dei testi. "
              "Nessun altro testo.")
    return [{"role": "system", "content": system},
            {"role": "user", "content": numbered}]


class LiteLLMSentimentScorer:
    @staticmethod
    def _parse(out: str, n: int) -> list[float] | None:
        m = re.search(r"\[.*?\]", out or "", re.DOTALL)
        if not m:
            return None
        try:
            arr = json.loads(m.group(0))
        except json.JSONDecodeError:
            return None
        if not isinstance(arr, list) or len(arr) != n:
            return None
        try:
            return [max(-1.0, min(1.0, float(x))) for x in arr]
        except (TypeError, ValueError):
            return None

    def score(self, texts: list[str], *, model: str | None = None,
              db=None, org_id=None) -> list[float] | None:
        out = complete(_build_messages(texts), model=model, db=db, org_id=org_id)
        return self._parse(out, len(texts))


class FakeSentimentScorer:
    def __init__(self, value: float = 0.5, fail: bool = False):
        self.value, self.fail = value, fail

    def score(self, texts, *, model=None, db=None, org_id=None):
        return None if self.fail else [self.value] * len(texts)


def get_sentiment_scorer() -> SentimentScorer:
    return LiteLLMSentimentScorer()
```

- [ ] **Step 3.4: Implementa `backend/app/api/sentiment.py`** (router modello schema.py, job con seam testabili):

```python
"""Endpoint + job in background per l'arricchimento del sentiment mancante."""
import threading

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.ai.sentiment import SentimentScorer, get_sentiment_scorer
from app.api.analytics import _require_project
from app.api.deps import AuthCtx, get_current_user
from app.db import get_db
from app.metrics import graph_cache
from app.models.mention import Mention

router = APIRouter(tags=["sentiment"])

_BATCH = 20
_JOBS: dict[int, dict] = {}          # {project_id: {status, total, done, failed}}
_LOCK = threading.Lock()
_SESSION_FACTORY = None              # i test lo puntano al loro engine


def _session_factory():
    if _SESSION_FACTORY is not None:
        return _SESSION_FACTORY
    from app.db import SessionLocal
    return SessionLocal


def _spawn(target) -> None:          # seam: i test lo rendono inline/no-op
    threading.Thread(target=target, daemon=True).start()


def _target_filter(q, project_id: int):
    return q.filter(Mention.project_id == project_id,
                    Mention.sentiment.is_(None),
                    Mention.text.isnot(None),
                    Mention.spam.isnot(True),
                    Mention.is_duplicate.isnot(True))


def _run_job(project_id: int, scorer: SentimentScorer, org_id: int | None) -> None:
    job = _JOBS[project_id]
    factory = _session_factory()
    db = factory()
    try:
        while True:
            rows = (_target_filter(db.query(Mention.id, Mention.text), project_id)
                    .order_by(Mention.id).limit(_BATCH).offset(job["failed"]).all())
            if not rows:
                break
            scores = None
            try:
                scores = scorer.score([t for _, t in rows], db=db, org_id=org_id)
            except Exception:
                scores = None
            if scores is None:
                job["failed"] += len(rows)
                continue
            for (mid, _), s in zip(rows, scores):
                db.query(Mention).filter(Mention.id == mid).update({"sentiment": s})
            db.commit()
            job["done"] += len(rows)
        job["status"] = "done"
    except Exception:
        db.rollback()
        job["status"] = "error"
    finally:
        db.close()
        graph_cache.panels.clear()
        graph_cache.brand_ids.clear()
        graph_cache.clear()


@router.post("/projects/{project_id}/sentiment/enrich", status_code=202)
def start_enrich(project_id: int, db: Session = Depends(get_db),
                 scorer: SentimentScorer = Depends(get_sentiment_scorer),
                 ctx: AuthCtx = Depends(get_current_user)) -> dict:
    _require_project(db, project_id, ctx)
    with _LOCK:
        if _JOBS.get(project_id, {}).get("status") == "running":
            raise HTTPException(status_code=409, detail="Arricchimento gia' in corso")
        total = _target_filter(db.query(func.count(Mention.id)), project_id).scalar() or 0
        _JOBS[project_id] = {"status": "running", "total": total, "done": 0, "failed": 0}
    _spawn(lambda: _run_job(project_id, scorer, ctx.org_id))
    return {"total": total}


@router.get("/projects/{project_id}/sentiment/enrich/status")
def enrich_status(project_id: int, db: Session = Depends(get_db),
                  ctx: AuthCtx = Depends(get_current_user)) -> dict:
    _require_project(db, project_id, ctx)
    remaining = _target_filter(db.query(func.count(Mention.id)), project_id).scalar() or 0
    job = _JOBS.get(project_id)
    if job is None:
        return {"status": "idle", "total": 0, "done": 0, "failed": 0, "remaining": remaining}
    return {**job, "remaining": remaining}
```

NB implementer: il paging `offset(job["failed"])` serve a saltare le righe dei batch falliti (restano NULL e rientrerebbero nella stessa query all'infinito). Verifica il giro a mano: batch ok → le righe scritte ESCONO dal filtro (sentiment non più NULL), offset costante = failed correnti; batch fallito → failed cresce → offset salta quelle righe. Aggiungi in `main.py` l'import e `app.include_router(sentiment.router)` dopo `ask.router`.

- [ ] **Step 3.5: conftest** — accanto agli altri override (conftest.py:75-82) aggiungi:

```python
    from app.ai.sentiment import FakeSentimentScorer
    from app.ai.sentiment import get_sentiment_scorer
    app.dependency_overrides[get_sentiment_scorer] = lambda: FakeSentimentScorer()
```

e nel teardown/pop esistente (se c'è) la voce corrispondente; inoltre PRIMA di ogni test il registro job va pulito: aggiungi nella fixture `client` (accanto ai clear delle cache):

```python
    from app.api import sentiment as _sentiment_api
    _sentiment_api._JOBS.clear()
    _sentiment_api._SESSION_FACTORY = None
```

- [ ] **Step 3.6: Run GREEN** — `python -m pytest tests/test_sentiment_enrich.py -q` → PASS.

- [ ] **Step 3.7: Suite intera** — `python -m pytest -q` → verde.

- [ ] **Step 3.8: SMOKE POSTGRES** — container `ri-citest-db` :5544 (pg_isready in loop), poi:
`TEST_DATABASE_URL=postgresql+psycopg://postgres:pg@localhost:5544/citest python -m pytest tests/test_sentiment_enrich.py tests/test_jsonsrc.py tests/test_json_mapping.py tests/test_ingest_confirm_api.py -q` → verde (UPDATE sentiment + bulk insert su PG reale).

- [ ] **Step 3.9: Commit**

```bash
git add backend/app/ai/sentiment.py backend/app/api/sentiment.py backend/app/main.py backend/tests/conftest.py backend/tests/test_sentiment_enrich.py
git commit -m "feat(sentiment): job LLM in background per il sentiment mancante (bottone manuale)" -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

### Task 4: Frontend — card Sentiment nella sezione Dati

**Files:**
- Modify: `frontend/src/api.ts` (tipi + 2 funzioni, pattern fetchPeakSummary/generateThemes)
- Create: `frontend/src/components/SentimentEnrichCard.tsx`
- Modify: `frontend/src/App.tsx` (sezione "dati" :111-115, card tra `DatasetList` e `MentionsTable`)
- Test: `frontend/src/api.test.ts` (o file test api esistente — stesso pattern delle funzioni già testate)

**Interfaces:**
- Consumes: `POST /projects/{id}/sentiment/enrich` → `{total}` (202, 409 se running); `GET /projects/{id}/sentiment/enrich/status` → `{status, total, done, failed, remaining}` (Task 3).
- Produces: `startSentimentEnrich(projectId: number): Promise<{ total: number }>`; `getSentimentEnrichStatus(projectId: number): Promise<SentimentEnrichStatus>`; componente `<SentimentEnrichCard projectId={n} reloadKey={k} />`.

- [ ] **Step 4.1: api.ts** —

```ts
export interface SentimentEnrichStatus {
  status: "idle" | "running" | "done" | "error";
  total: number;
  done: number;
  failed: number;
  remaining: number;
}

export async function getSentimentEnrichStatus(projectId: number): Promise<SentimentEnrichStatus> {
  const r = await apiFetch(`/projects/${projectId}/sentiment/enrich/status`);
  if (!r.ok) throw new Error(`getSentimentEnrichStatus failed: ${r.status}`);
  return r.json();
}

export async function startSentimentEnrich(projectId: number): Promise<{ total: number }> {
  const r = await apiFetch(`/projects/${projectId}/sentiment/enrich`, { method: "POST" });
  if (!r.ok) throw new Error(`startSentimentEnrich failed: ${r.status}`);
  return r.json();
}
```

- [ ] **Step 4.2: Test api (vitest)** — nel file di test api esistente aggiungi 2 test sul pattern dei vicini (mock fetch → URL e method giusti, parsing risposta, throw su !ok). Run: `cd frontend && npx vitest run` → verdi.

- [ ] **Step 4.3: `SentimentEnrichCard.tsx`** —

```tsx
import { useCallback, useEffect, useRef, useState } from "react";
import { getSentimentEnrichStatus, startSentimentEnrich, SentimentEnrichStatus } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";

export function SentimentEnrichCard({ projectId, reloadKey = 0 }: { projectId: number; reloadKey?: number }) {
  const [st, setSt] = useState<SentimentEnrichStatus | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);

  const refresh = useCallback(() => {
    getSentimentEnrichStatus(projectId).then(setSt).catch(() => setErr("Stato non disponibile"));
  }, [projectId]);

  useEffect(() => { refresh(); }, [refresh, reloadKey]);

  useEffect(() => {
    if (st?.status === "running" && !timer.current) {
      timer.current = setInterval(refresh, 2000);
    }
    if (st?.status !== "running" && timer.current) {
      clearInterval(timer.current); timer.current = null;
    }
    return () => { if (timer.current) { clearInterval(timer.current); timer.current = null; } };
  }, [st?.status, refresh]);

  const start = async () => {
    setErr(null);
    try { await startSentimentEnrich(projectId); refresh(); }
    catch { setErr("Avvio non riuscito (job già in corso o chiave LLM mancante)"); }
  };

  if (!st) return null;
  const pct = st.total > 0 ? Math.round(((st.done + st.failed) / st.total) * 100) : 0;
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Sentiment AI</CardTitle></CardHeader>
      <CardContent className="space-y-2 text-sm">
        {st.status === "running" ? (
          <>
            <div>Calcolo in corso… {st.done + st.failed}/{st.total}</div>
            <div className="h-2 w-full rounded bg-muted">
              <div className="h-2 rounded bg-primary" style={{ width: `${pct}%` }} />
            </div>
          </>
        ) : (
          <>
            <div className="text-muted-foreground">
              {st.remaining > 0
                ? `${st.remaining.toLocaleString("it-IT")} post senza sentiment`
                : "Tutti i post hanno un sentiment"}
              {st.status === "done" && ` · ultimo giro: ${st.done} calcolati${st.failed ? `, ${st.failed} falliti` : ""}`}
            </div>
            <Button size="sm" disabled={st.remaining === 0} onClick={start}>
              Calcola sentiment mancante ({st.remaining.toLocaleString("it-IT")})
            </Button>
          </>
        )}
        {err && <div className="text-neg">{err}</div>}
      </CardContent>
    </Card>
  );
}
```

(verifica gli import reali di Card/Button nel repo e il token colore per l'errore — usa quello che usano i vicini.)

- [ ] **Step 4.4: App.tsx** — nella sezione "dati" (righe 111-115), tra `DatasetList` e `MentionsTable`:

```tsx
<SentimentEnrichCard projectId={projectId} reloadKey={reloadKey} />
```

(con l'import relativo; usa la stessa prop di reload che invalida DatasetList dopo un import, così il conteggio si aggiorna.)

- [ ] **Step 4.5: Build + vitest** — `cd frontend && npx vitest run && npm run build` → verdi/pulita.

- [ ] **Step 4.6: Commit**

```bash
git add frontend/src/api.ts frontend/src/components/SentimentEnrichCard.tsx frontend/src/App.tsx frontend/src/api.test.ts
git commit -m "feat(frontend): card Sentiment AI con job in background e progress (sezione Dati)" -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Finishing (fuori dai task, controller)

1. Review finale whole-branch (opus) → fix → merge su main → push.
2. Deploy: `docker compose -f docker-compose.yml -f docker-compose.local8002.yml up -d --build backend frontend`.
3. **SMOKE FILE REALI**: login :5200 → nuovo progetto di prova → upload `~/Downloads/Intelligence/dataset_tiktok-scraper_*.json` e `dataset_linkedin-profile-posts_*.json` → wizard: 5 campi chiave ✓, content+commentary entrambi su text → confirm → sezione Dati: canali TikTok/LinkedIn, commenti LinkedIn con testo → bottone "Calcola sentiment mancante (175)" → progress → dashboard con sentiment popolato.
4. Guida test per l'utente + aggiornamento memoria/CLAUDE.md + commit docs.

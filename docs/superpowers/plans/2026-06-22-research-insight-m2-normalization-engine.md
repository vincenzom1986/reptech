# Research.Insight — M2: Motore di normalizzazione auto-adattivo — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Sostituire l'ingest singolo-CSV di M1 con un motore auto-adattivo che accetta più file CSV/Excel/zip, ne rileva struttura/encoding, propone il mapping verso il `mention schema` (template → euristica → LLM), lo fa confermare/correggere all'utente, normalizza/deduplica/scrive, e salva template riusabili.

**Architecture:** Moduli motore puri e testabili in `backend/app/ingest/` (fingerprint, classify, dedup, mapping, extract) + layer LLM provider-agnostico (LiteLLM) dietro un'interfaccia `MappingSuggester` mockabile. API FastAPI a due fasi (`preview` → `confirm`) con staging dei file su disco per `upload_id`. Frontend React a wizard (upload multi-file → review mapping → conferma). Nuova tabella `mapping_templates`, `datasets` estesa, migration Alembic additiva.

**Tech Stack:** Python 3.11+, FastAPI, SQLAlchemy 2.0, Alembic, Polars, **LiteLLM**, **charset-normalizer**, **rapidfuzz**, **fastexcel**; React 18 + TS + Vite + Tailwind; pytest, Vitest, Playwright (verifica).

## Global Constraints

- **Python:** 3.11+. **Node:** 20+. **PostgreSQL:** 16 (runtime). Test backend su SQLite in-memory → **tipi portabili** (`JSON`, non `JSONB`; nessun tipo Postgres-specifico).
- **Schema canonico mention (M1, invariato):** `text, url, channel, source_tool, external_id, author_handle, author_name, author_followers, published_at, language, media_type, likes, comments, shares, views, reach, engagement, sentiment, country`. Campi array/JSON (`topics, keywords, tags, emotions`) restano M3.
- **Sentiment** float ∈ [−1,+1]; label positive/neutral/negative → 1.0/0.0/−1.0 (già in `normalize.py`).
- **LLM provider-agnostico:** modello da `settings.llm_model` (default `anthropic/claude-sonnet-4-6`), sovrascrivibile via env `LLM_MODEL`. Chiavi per-provider nell'ambiente (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, …). **Nessuna chiamata LLM reale nei test** (interfaccia mockata).
- **No secrets in code.** Config via env / `.env` (gitignored); `.env.example` committato.
- **Commit:** Conventional Commits (`feat:`, `test:`, `chore:`, `docs:`). Terminare i messaggi con il trailer `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.
- **Compat:** l'endpoint M1 `POST /projects/{id}/ingest/csv` viene **rimosso**; `tests/test_ingest_api.py` riscritto sul flusso `preview`/`confirm`.

---

## File Structure

**Backend — creati:**
- `backend/app/ingest/fingerprint.py` — `normalize_header`, `fingerprint`.
- `backend/app/ingest/classify.py` — `classify` (granularità).
- `backend/app/ingest/dedup.py` — `dedup_key`, `dedup`.
- `backend/app/ingest/ai/__init__.py`, `backend/app/ingest/ai/llm.py` — wrapper LiteLLM.
- `backend/app/ingest/ai/mapping_suggest.py` — `MappingSuggester` (Protocol), `FakeMappingSuggester`, `LiteLLMMappingSuggester`.
- `backend/app/ingest/mapping.py` — `FIELD_ALIASES`, `ColumnProposal`, `propose_mapping`.
- `backend/app/ingest/extract.py` — `ExtractedFile`, `extract_files`, `read_dataframe`.
- `backend/app/models/mapping_template.py` — `MappingTemplate`.
- `backend/app/schemas/ingest.py` — pydantic preview/confirm.
- `backend/app/api/schema.py` — `GET /schema/fields`.
- `backend/alembic/versions/xxxx_m2_engine.py` — migration.
- Test: `backend/tests/test_fingerprint.py`, `test_classify.py`, `test_dedup.py`, `test_mapping_suggest.py`, `test_mapping.py`, `test_extract.py`, `test_schema_api.py`, `test_models_m2.py`, `test_ingest_preview_api.py`, `test_ingest_confirm_api.py`.

**Backend — modificati:**
- `backend/requirements.txt` — nuove dep.
- `backend/app/config.py` — `llm_model`, `staging_dir`.
- `backend/app/ingest/normalize.py` — `FIELD_DESCRIPTIONS`.
- `backend/app/models/dataset.py` — colonne nuove.
- `backend/app/models/__init__.py` — registra `MappingTemplate`.
- `backend/app/api/ingest.py` — riscritto (`preview` + `confirm` + dependency suggester).
- `backend/app/main.py` — include `schema.router`.
- `backend/tests/test_ingest_api.py` — rimosso/riscritto.
- `backend/tests/conftest.py` — fixture `fake_suggester` + override.
- `.env.example`, `.gitignore`.

**Frontend — modificati/creati:**
- `frontend/src/api.ts` — `previewIngest`, `confirmIngest`, `getSchemaFields` + tipi.
- `frontend/src/components/UploadPanel.tsx` — riscritto multi-file.
- `frontend/src/components/MappingReview.tsx` — nuovo.
- `frontend/src/App.tsx` — wiring wizard.
- `frontend/src/api.test.ts` — test nuove funzioni.

---

## Task 1: Dipendenze, config e staging

**Files:**
- Modify: `backend/requirements.txt`, `backend/app/config.py`, `.env.example`, `.gitignore`
- Test: `backend/tests/test_config_m2.py`

**Interfaces:**
- Consumes: `app.config:settings` (M1).
- Produces: `settings.llm_model: str`, `settings.staging_dir: str`.

- [ ] **Step 1: Aggiungi le dipendenze a `backend/requirements.txt`**

Aggiungi in coda (mantieni le righe M1 esistenti):
```text
litellm>=1.40
charset-normalizer>=3.3
rapidfuzz>=3.9
fastexcel>=0.10
```

- [ ] **Step 2: Installa le dipendenze**

Run:
```bash
cd backend && source .venv/bin/activate && pip install -r requirements.txt
```
Expected: install ok di litellm, charset-normalizer, rapidfuzz, fastexcel.

- [ ] **Step 3: Scrivi il test — `backend/tests/test_config_m2.py`**

```python
from app.config import Settings


def test_settings_have_llm_and_staging_defaults():
    s = Settings()
    assert s.llm_model
    assert "/" in s.llm_model  # provider/model form per LiteLLM
    assert s.staging_dir
```

- [ ] **Step 4: Esegui il test (deve fallire)**

Run: `cd backend && pytest tests/test_config_m2.py -v`
Expected: FAIL con `AttributeError: 'Settings' object has no attribute 'llm_model'`.

- [ ] **Step 5: Estendi `backend/app/config.py`**

Aggiungi i due campi alla classe `Settings` (dopo `cors_origins`):
```python
    llm_model: str = "anthropic/claude-sonnet-4-6"
    staging_dir: str = "./.staging"
```

- [ ] **Step 6: Esegui il test (deve passare)**

Run: `cd backend && pytest tests/test_config_m2.py -v`
Expected: PASS.

- [ ] **Step 7: Aggiorna `.env.example`**

Sostituisci il contenuto con:
```bash
DATABASE_URL=postgresql+psycopg://postgres:postgres@db:5432/research_insight
CORS_ORIGINS=http://localhost:5173
LLM_MODEL=anthropic/claude-sonnet-4-6
STAGING_DIR=./.staging
ANTHROPIC_API_KEY=
OPENAI_API_KEY=
```

- [ ] **Step 8: Aggiorna `.gitignore`**

Aggiungi in coda:
```gitignore

# Ingest staging (M2)
.staging/
```

- [ ] **Step 9: Commit**

```bash
git add backend/requirements.txt backend/app/config.py backend/tests/test_config_m2.py .env.example .gitignore
git commit -m "feat: M2 config (LLM_MODEL, STAGING_DIR) e dipendenze motore"
```

---

## Task 2: Fingerprint della struttura

**Files:**
- Create: `backend/app/ingest/fingerprint.py`
- Test: `backend/tests/test_fingerprint.py`

**Interfaces:**
- Consumes: stdlib `hashlib`, `re`.
- Produces:
  - `normalize_header(header: str) -> str` (lowercase, trim, punteggiatura→spazio, spazi collassati).
  - `fingerprint(headers: list[str]) -> str` (sha1 esadecimale del set ordinato di header normalizzati).

- [ ] **Step 1: Scrivi il test — `backend/tests/test_fingerprint.py`**

```python
from app.ingest.fingerprint import fingerprint, normalize_header


def test_normalize_header_lowercases_and_strips_punctuation():
    assert normalize_header("  Author Name! ") == "author name"
    assert normalize_header("Author_Handle") == "author handle"


def test_fingerprint_is_order_independent():
    a = fingerprint(["Author", "Message", "Likes"])
    b = fingerprint(["Likes", "Author", "Message"])
    assert a == b


def test_fingerprint_changes_with_different_headers():
    a = fingerprint(["Author", "Message"])
    b = fingerprint(["Author", "Message", "Sentiment"])
    assert a != b


def test_fingerprint_is_stable_hex():
    fp = fingerprint(["Author", "Message"])
    assert isinstance(fp, str) and len(fp) == 40
```

- [ ] **Step 2: Esegui il test (deve fallire)**

Run: `cd backend && pytest tests/test_fingerprint.py -v`
Expected: FAIL con `ModuleNotFoundError: No module named 'app.ingest.fingerprint'`.

- [ ] **Step 3: Crea `backend/app/ingest/fingerprint.py`**

```python
from __future__ import annotations

import hashlib
import re

_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def normalize_header(header: str) -> str:
    lowered = str(header).strip().lower()
    spaced = _NON_ALNUM.sub(" ", lowered)
    return " ".join(spaced.split())


def fingerprint(headers: list[str]) -> str:
    normalized = sorted({normalize_header(h) for h in headers if normalize_header(h)})
    joined = "|".join(normalized)
    return hashlib.sha1(joined.encode("utf-8")).hexdigest()
```

- [ ] **Step 4: Esegui il test (deve passare)**

Run: `cd backend && pytest tests/test_fingerprint.py -v`
Expected: tutti PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/ingest/fingerprint.py backend/tests/test_fingerprint.py
git commit -m "feat: fingerprint stabile della struttura header"
```

---

## Task 3: Classificazione granularità

**Files:**
- Create: `backend/app/ingest/classify.py`
- Test: `backend/tests/test_classify.py`

**Interfaces:**
- Consumes: `app.ingest.fingerprint:normalize_header`.
- Produces: `classify(headers: list[str], sample_rows: list[dict]) -> tuple[str, str]` → `("mention"|"aggregate", reason)`.

- [ ] **Step 1: Scrivi il test — `backend/tests/test_classify.py`**

```python
from app.ingest.classify import classify


def test_classify_mention_when_content_columns_present():
    g, _ = classify(["Author", "Message", "Date", "Likes"], [])
    assert g == "mention"


def test_classify_aggregate_when_only_metrics_and_date():
    g, _ = classify(["Date", "Volume", "Reach", "Share of Voice"], [])
    assert g == "aggregate"


def test_classify_defaults_to_mention_when_unclear():
    g, _ = classify(["Foo", "Bar"], [])
    assert g == "mention"
```

- [ ] **Step 2: Esegui il test (deve fallire)**

Run: `cd backend && pytest tests/test_classify.py -v`
Expected: FAIL con `ModuleNotFoundError`.

- [ ] **Step 3: Crea `backend/app/ingest/classify.py`**

```python
from __future__ import annotations

from app.ingest.fingerprint import normalize_header

_CONTENT_SIGNALS = (
    "text", "testo", "message", "messaggio", "post", "content", "contenuto",
    "snippet", "body", "author", "autore", "user", "handle", "url", "link",
    "permalink", "external id", "post id",
)
_DATE_SIGNALS = ("date", "data", "datetime", "timestamp", "day", "giorno", "published")
_METRIC_SIGNALS = (
    "volume", "mentions", "count", "total", "reach", "impression", "impressioni",
    "share of voice", "sov", "sentiment pos", "sentiment neg",
)


def _has(norm_headers: list[str], signals: tuple[str, ...]) -> bool:
    return any(any(sig in h for sig in signals) for h in norm_headers)


def classify(headers: list[str], sample_rows: list[dict]) -> tuple[str, str]:
    norm = [normalize_header(h) for h in headers]
    if _has(norm, _CONTENT_SIGNALS):
        return "mention", "colonne di contenuto/autore/url presenti"
    if _has(norm, _DATE_SIGNALS) and _has(norm, _METRIC_SIGNALS):
        return "aggregate", "solo metriche + data, nessun contenuto per riga"
    return "mention", "default: nessun segnale aggregato chiaro"
```

- [ ] **Step 4: Esegui il test (deve passare)**

Run: `cd backend && pytest tests/test_classify.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/ingest/classify.py backend/tests/test_classify.py
git commit -m "feat: classificazione granularità mention vs aggregato"
```

---

## Task 4: Deduplica

**Files:**
- Create: `backend/app/ingest/dedup.py`
- Test: `backend/tests/test_dedup.py`

**Interfaces:**
- Consumes: nulla.
- Produces:
  - `dedup_key(record: dict) -> str | None` (`ext:<external_id>` o `url:<url>` o `None`).
  - `dedup(records: list[dict], existing_keys: set[str]) -> tuple[list[dict], int]` (kept, skipped_count).

- [ ] **Step 1: Scrivi il test — `backend/tests/test_dedup.py`**

```python
from app.ingest.dedup import dedup, dedup_key


def test_dedup_key_prefers_external_id():
    assert dedup_key({"external_id": "123", "url": "u"}) == "ext:123"
    assert dedup_key({"url": "http://x"}) == "url:http://x"
    assert dedup_key({"text": "no keys"}) is None


def test_dedup_removes_within_batch_and_against_existing():
    records = [
        {"external_id": "1", "text": "a"},
        {"external_id": "1", "text": "dup in batch"},
        {"url": "http://y", "text": "b"},
        {"text": "no key kept"},
    ]
    kept, skipped = dedup(records, existing_keys={"url:http://y"})
    assert skipped == 2  # batch dup + existing url
    texts = [r["text"] for r in kept]
    assert texts == ["a", "no key kept"]
```

- [ ] **Step 2: Esegui il test (deve fallire)**

Run: `cd backend && pytest tests/test_dedup.py -v`
Expected: FAIL con `ModuleNotFoundError`.

- [ ] **Step 3: Crea `backend/app/ingest/dedup.py`**

```python
from __future__ import annotations


def dedup_key(record: dict) -> str | None:
    ext = record.get("external_id")
    if ext:
        return f"ext:{ext}"
    url = record.get("url")
    if url:
        return f"url:{url}"
    return None


def dedup(records: list[dict], existing_keys: set[str]) -> tuple[list[dict], int]:
    seen = set(existing_keys)
    kept: list[dict] = []
    skipped = 0
    for record in records:
        key = dedup_key(record)
        if key is not None and key in seen:
            skipped += 1
            continue
        if key is not None:
            seen.add(key)
        kept.append(record)
    return kept, skipped
```

- [ ] **Step 4: Esegui il test (deve passare)**

Run: `cd backend && pytest tests/test_dedup.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/ingest/dedup.py backend/tests/test_dedup.py
git commit -m "feat: deduplica per external_id/url dentro batch e progetto"
```

---

## Task 5: Layer LLM (LiteLLM) e MappingSuggester

**Files:**
- Create: `backend/app/ingest/ai/__init__.py` (vuoto), `backend/app/ingest/ai/llm.py`, `backend/app/ingest/ai/mapping_suggest.py`
- Test: `backend/tests/test_mapping_suggest.py`

**Interfaces:**
- Consumes: `litellm`, `app.config:settings`, `app.ingest.normalize:FIELD_TYPES`.
- Produces:
  - `app.ingest.ai.llm:complete(messages: list[dict], *, model: str | None = None, response_format=None) -> str`.
  - `MappingSuggester` (Protocol) con `suggest(headers, sample_rows, unresolved) -> dict[str, str | None]`.
  - `FakeMappingSuggester(mapping: dict[str, str | None])` — deterministico per i test.
  - `LiteLLMMappingSuggester(complete_fn=None, valid_fields=None)` — usa `complete`; `_parse(raw, unresolved)` valida i target contro i campi canonici.

- [ ] **Step 1: Scrivi il test — `backend/tests/test_mapping_suggest.py`**

```python
import json

from app.ingest.ai.mapping_suggest import FakeMappingSuggester, LiteLLMMappingSuggester


def test_fake_suggester_returns_only_unresolved():
    s = FakeMappingSuggester({"Msg": "text", "Who": "author_handle"})
    out = s.suggest(["Msg", "Who", "X"], [], ["Msg", "X"])
    assert out == {"Msg": "text", "X": None}


def test_litellm_suggester_parses_and_validates_json():
    def fake_complete(messages, **kwargs):
        return 'Here:\n```json\n{"Msg": "text", "Bogus": "not_a_field"}\n```'

    s = LiteLLMMappingSuggester(complete_fn=fake_complete)
    out = s.suggest(["Msg", "Bogus"], [{"Msg": "hi"}], ["Msg", "Bogus"])
    assert out["Msg"] == "text"
    assert out["Bogus"] is None  # invalid target rejected


def test_litellm_suggester_handles_bad_output():
    s = LiteLLMMappingSuggester(complete_fn=lambda *a, **k: "not json at all")
    out = s.suggest(["A"], [], ["A"])
    assert out == {"A": None}
```

- [ ] **Step 2: Esegui il test (deve fallire)**

Run: `cd backend && pytest tests/test_mapping_suggest.py -v`
Expected: FAIL con `ModuleNotFoundError`.

- [ ] **Step 3: Crea `backend/app/ingest/ai/__init__.py` (vuoto) e `backend/app/ingest/ai/llm.py`**

`ai/__init__.py`: file vuoto.

`ai/llm.py`:
```python
from __future__ import annotations

from app.config import settings


def complete(messages: list[dict], *, model: str | None = None, response_format=None) -> str:
    import litellm  # import lazy: i test non importano la rete

    response = litellm.completion(
        model=model or settings.llm_model,
        messages=messages,
        response_format=response_format,
    )
    return response.choices[0].message.content or ""
```

- [ ] **Step 4: Crea `backend/app/ingest/ai/mapping_suggest.py`**

```python
from __future__ import annotations

import json
import re
from typing import Callable, Protocol

from app.ingest.normalize import FIELD_TYPES

_JSON_BLOCK = re.compile(r"\{.*\}", re.DOTALL)


class MappingSuggester(Protocol):
    def suggest(
        self, headers: list[str], sample_rows: list[dict], unresolved: list[str]
    ) -> dict[str, str | None]: ...


class FakeMappingSuggester:
    def __init__(self, mapping: dict[str, str | None]) -> None:
        self._mapping = mapping

    def suggest(self, headers, sample_rows, unresolved):
        return {col: self._mapping.get(col) for col in unresolved}


def _extract_json(raw: str) -> dict:
    match = _JSON_BLOCK.search(raw)
    if not match:
        return {}
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return {}


class LiteLLMMappingSuggester:
    def __init__(
        self,
        complete_fn: Callable[..., str] | None = None,
        valid_fields: set[str] | None = None,
    ) -> None:
        self._complete = complete_fn
        self._valid = valid_fields or set(FIELD_TYPES)

    def _complete_fn(self) -> Callable[..., str]:
        if self._complete is not None:
            return self._complete
        from app.ingest.ai.llm import complete

        return complete

    def _build_prompt(self, headers, sample_rows, unresolved) -> str:
        fields = ", ".join(sorted(self._valid))
        samples = json.dumps(sample_rows[:3], ensure_ascii=False)
        cols = ", ".join(unresolved)
        return (
            "Sei un assistente che mappa le colonne di un export di social listening "
            "verso uno schema canonico di 'mention'.\n"
            f"Campi canonici ammessi: {fields}.\n"
            f"Colonne da mappare: {cols}.\n"
            f"Tutte le intestazioni del file: {', '.join(headers)}.\n"
            f"Righe campione (JSON): {samples}.\n"
            "Rispondi SOLO con un oggetto JSON {colonna: campo_canonico|null}. "
            "Usa null se nessun campo canonico è adatto."
        )

    def _parse(self, raw: str, unresolved: list[str]) -> dict[str, str | None]:
        data = _extract_json(raw)
        out: dict[str, str | None] = {}
        for col in unresolved:
            field = data.get(col)
            out[col] = field if field in self._valid else None
        return out

    def suggest(self, headers, sample_rows, unresolved):
        prompt = self._build_prompt(headers, sample_rows, unresolved)
        raw = self._complete_fn()([{"role": "user", "content": prompt}])
        return self._parse(raw, unresolved)
```

- [ ] **Step 5: Esegui il test (deve passare)**

Run: `cd backend && pytest tests/test_mapping_suggest.py -v`
Expected: PASS (nessuna chiamata reale: `complete_fn` iniettata).

- [ ] **Step 6: Commit**

```bash
git add backend/app/ingest/ai/ backend/tests/test_mapping_suggest.py
git commit -m "feat: layer LLM LiteLLM + MappingSuggester (fake e litellm)"
```

---

## Task 6: Proposta di mapping a 3 livelli

**Files:**
- Create: `backend/app/ingest/mapping.py`
- Test: `backend/tests/test_mapping.py`

**Interfaces:**
- Consumes: `app.ingest.fingerprint:normalize_header`, `app.ingest.normalize:FIELD_TYPES`, `app.ingest.ai.mapping_suggest:MappingSuggester`, `rapidfuzz`.
- Produces:
  - `FIELD_ALIASES: dict[str, set[str]]`.
  - `ColumnProposal` (dataclass: `column, canonical_field, confidence, source`).
  - `propose_mapping(headers, sample_rows, *, template=None, suggester=None) -> list[ColumnProposal]`.

- [ ] **Step 1: Scrivi il test — `backend/tests/test_mapping.py`**

```python
from app.ingest.ai.mapping_suggest import FakeMappingSuggester
from app.ingest.mapping import propose_mapping


def _by_col(proposals):
    return {p.column: p for p in proposals}


def test_heuristic_exact_alias_match():
    props = _by_col(propose_mapping(["Author", "Message", "Likes"], []))
    assert props["Author"].canonical_field == "author_handle"
    assert props["Author"].source == "heuristic"
    assert props["Message"].canonical_field == "text"
    assert props["Likes"].canonical_field == "likes"


def test_template_takes_priority():
    template = {"Autore": "author_handle"}
    props = _by_col(propose_mapping(["Autore"], [], template=template))
    assert props["Autore"].canonical_field == "author_handle"
    assert props["Autore"].source == "template"
    assert props["Autore"].confidence == 1.0


def test_ai_fallback_for_unresolved_columns():
    suggester = FakeMappingSuggester({"Xyz": "text"})
    props = _by_col(propose_mapping(["Xyz"], [{"Xyz": "ciao"}], suggester=suggester))
    assert props["Xyz"].canonical_field == "text"
    assert props["Xyz"].source == "ai"


def test_unmapped_when_no_match_and_no_suggester():
    props = _by_col(propose_mapping(["Zzz"], []))
    assert props["Zzz"].canonical_field is None
    assert props["Zzz"].source == "unmapped"
```

- [ ] **Step 2: Esegui il test (deve fallire)**

Run: `cd backend && pytest tests/test_mapping.py -v`
Expected: FAIL con `ModuleNotFoundError`.

- [ ] **Step 3: Crea `backend/app/ingest/mapping.py`**

```python
from __future__ import annotations

from dataclasses import dataclass

from rapidfuzz import fuzz

from app.ingest.ai.mapping_suggest import MappingSuggester
from app.ingest.fingerprint import normalize_header
from app.ingest.normalize import FIELD_TYPES

FIELD_ALIASES: dict[str, set[str]] = {
    "author_handle": {"author", "autore", "user", "username", "handle", "screen name", "profilo", "account"},
    "author_name": {"author name", "name", "nome", "full name", "display name", "nome autore"},
    "text": {"text", "testo", "message", "messaggio", "post", "content", "contenuto", "snippet", "body"},
    "url": {"url", "link", "permalink", "post url", "indirizzo", "web"},
    "external_id": {"id", "post id", "external id", "tweet id", "mention id", "uid"},
    "channel": {"channel", "canale", "platform", "piattaforma", "source", "network", "social network"},
    "source_tool": {"tool", "source tool", "strumento"},
    "published_at": {"date", "data", "datetime", "published", "published at", "timestamp", "created", "created at", "data pubblicazione"},
    "language": {"language", "lingua", "lang", "idioma"},
    "media_type": {"media type", "type", "tipo", "content type", "tipo contenuto"},
    "author_followers": {"followers", "follower", "seguaci", "audience", "fan", "fans"},
    "likes": {"likes", "like", "mi piace", "favorites", "reactions", "reazioni"},
    "comments": {"comments", "commenti", "replies", "risposte"},
    "shares": {"shares", "share", "condivisioni", "retweets", "reposts"},
    "views": {"views", "visualizzazioni", "impressions", "impressioni"},
    "reach": {"reach", "copertura"},
    "engagement": {"engagement", "interazioni", "engagement rate", "tasso engagement"},
    "sentiment": {"sentiment", "tono", "polarity", "polarita"},
    "country": {"country", "paese", "nazione", "geo", "location", "località"},
}

_FUZZY_THRESHOLD = 88


@dataclass
class ColumnProposal:
    column: str
    canonical_field: str | None
    confidence: float
    source: str  # template | heuristic | ai | unmapped


def _heuristic_match(header: str) -> tuple[str | None, float]:
    nh = normalize_header(header)
    if not nh:
        return None, 0.0
    for field, aliases in FIELD_ALIASES.items():
        if nh == field or nh in aliases:
            return field, 1.0
    best_field: str | None = None
    best_score = 0.0
    for field, aliases in FIELD_ALIASES.items():
        for alias in aliases | {field}:
            score = fuzz.ratio(nh, normalize_header(alias))
            if score > best_score:
                best_field, best_score = field, score
    if best_score >= _FUZZY_THRESHOLD:
        return best_field, round(best_score / 100.0, 3)
    return None, 0.0


def propose_mapping(
    headers: list[str],
    sample_rows: list[dict],
    *,
    template: dict[str, str] | None = None,
    suggester: MappingSuggester | None = None,
) -> list[ColumnProposal]:
    template_map = template or {}
    proposals: list[ColumnProposal] = []
    unresolved: list[str] = []
    for header in headers:
        mapped = template_map.get(header)
        if mapped in FIELD_TYPES:
            proposals.append(ColumnProposal(header, mapped, 1.0, "template"))
            continue
        field, confidence = _heuristic_match(header)
        if field is not None:
            proposals.append(ColumnProposal(header, field, confidence, "heuristic"))
        else:
            proposals.append(ColumnProposal(header, None, 0.0, "unmapped"))
            unresolved.append(header)

    if unresolved and suggester is not None:
        try:
            ai_map = suggester.suggest(headers, sample_rows, unresolved)
        except Exception:
            ai_map = {}
        index = {p.column: p for p in proposals}
        for column, field in ai_map.items():
            if field in FIELD_TYPES and column in index:
                proposal = index[column]
                proposal.canonical_field = field
                proposal.confidence = 0.6
                proposal.source = "ai"
    return proposals
```

- [ ] **Step 4: Esegui il test (deve passare)**

Run: `cd backend && pytest tests/test_mapping.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/ingest/mapping.py backend/tests/test_mapping.py
git commit -m "feat: proposta mapping a 3 livelli (template/euristica/AI) con alias e fuzzy"
```

---

## Task 7: Estrazione, sniffing e lettura (zip/CSV/Excel)

**Files:**
- Create: `backend/app/ingest/extract.py`
- Test: `backend/tests/test_extract.py`

**Interfaces:**
- Consumes: stdlib `zipfile`, `csv`, `io`, `pathlib`; `polars`, `charset_normalizer`.
- Produces:
  - `ExtractedFile` (dataclass: `filename, file_format, encoding, delimiter, staging_path, warnings`).
  - `extract_files(uploads: list[tuple[str, bytes]], staging_dir: str) -> list[ExtractedFile]`.
  - `read_dataframe(ef: ExtractedFile) -> polars.DataFrame` (tutte le colonne come stringa).

- [ ] **Step 1: Scrivi il test — `backend/tests/test_extract.py`**

```python
import io
import zipfile

from app.ingest.extract import extract_files, read_dataframe


def test_extract_plain_csv_sniffs_delimiter(tmp_path):
    data = b"Author;Message\n@joe;love it\n"
    files = extract_files([("export.csv", data)], str(tmp_path))
    assert len(files) == 1
    ef = files[0]
    assert ef.file_format == "csv"
    assert ef.delimiter == ";"
    df = read_dataframe(ef)
    assert df.columns == ["Author", "Message"]
    assert df.to_dicts()[0] == {"Author": "@joe", "Message": "love it"}


def test_extract_zip_yields_inner_files(tmp_path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("a.csv", "Author,Message\n@joe,hi\n")
        zf.writestr("b.csv", "Author,Message\n@ann,yo\n")
    files = extract_files([("bundle.zip", buf.getvalue())], str(tmp_path))
    names = sorted(f.filename for f in files)
    assert names == ["a.csv", "b.csv"]


def test_extract_skips_unsupported_files(tmp_path):
    files = extract_files([("readme.md", b"# hi")], str(tmp_path))
    assert files == []
```

- [ ] **Step 2: Esegui il test (deve fallire)**

Run: `cd backend && pytest tests/test_extract.py -v`
Expected: FAIL con `ModuleNotFoundError`.

- [ ] **Step 3: Crea `backend/app/ingest/extract.py`**

```python
from __future__ import annotations

import csv as csvmod
import io
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import polars as pl
from charset_normalizer import from_bytes

_DELIMITED = {".csv", ".tsv", ".txt"}
_EXCEL = {".xlsx"}


@dataclass
class ExtractedFile:
    filename: str
    file_format: str  # csv | tsv | xlsx
    encoding: str | None
    delimiter: str | None
    staging_path: str
    warnings: list[str] = field(default_factory=list)


def _detect_encoding(data: bytes) -> str:
    best = from_bytes(data).best()
    return (best.encoding if best else None) or "utf-8"


def _detect_delimiter(text: str) -> str:
    sample = "\n".join(text.splitlines()[:10])
    try:
        dialect = csvmod.Sniffer().sniff(sample, delimiters=",;\t|")
        return dialect.delimiter
    except csvmod.Error:
        return ","


def _stage_one(filename: str, data: bytes, staging: Path) -> ExtractedFile | None:
    ext = Path(filename).suffix.lower()
    base = Path(filename).name
    target = staging / base
    target.write_bytes(data)
    if ext in _EXCEL:
        return ExtractedFile(base, "xlsx", None, None, str(target))
    if ext in _DELIMITED:
        encoding = _detect_encoding(data)
        text = data.decode(encoding, errors="replace")
        delimiter = "\t" if ext == ".tsv" else _detect_delimiter(text)
        fmt = "tsv" if delimiter == "\t" else "csv"
        return ExtractedFile(base, fmt, encoding, delimiter, str(target))
    target.unlink(missing_ok=True)
    return None


def _extract_zip(data: bytes, staging: Path) -> list[ExtractedFile]:
    out: list[ExtractedFile] = []
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            inner = Path(info.filename).name
            if not inner or inner.startswith("."):
                continue
            ef = _stage_one(inner, zf.read(info), staging)
            if ef is not None:
                out.append(ef)
    return out


def extract_files(uploads: list[tuple[str, bytes]], staging_dir: str) -> list[ExtractedFile]:
    staging = Path(staging_dir)
    staging.mkdir(parents=True, exist_ok=True)
    out: list[ExtractedFile] = []
    for filename, data in uploads:
        if Path(filename).suffix.lower() == ".zip":
            out.extend(_extract_zip(data, staging))
        else:
            ef = _stage_one(filename, data, staging)
            if ef is not None:
                out.append(ef)
    return out


def read_dataframe(ef: ExtractedFile) -> pl.DataFrame:
    if ef.file_format == "xlsx":
        df = pl.read_excel(ef.staging_path)
        return df.with_columns(pl.all().cast(pl.Utf8, strict=False))
    raw = Path(ef.staging_path).read_bytes()
    text = raw.decode(ef.encoding or "utf-8", errors="replace")
    return pl.read_csv(
        io.BytesIO(text.encode("utf-8")),
        separator=ef.delimiter or ",",
        infer_schema_length=0,
    )
```

- [ ] **Step 4: Esegui il test (deve passare)**

Run: `cd backend && pytest tests/test_extract.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/ingest/extract.py backend/tests/test_extract.py
git commit -m "feat: estrazione zip + sniffing encoding/delimitatore + lettura Polars CSV/Excel"
```

---

## Task 8: Descrizioni campi canonici + endpoint `GET /schema/fields`

**Files:**
- Modify: `backend/app/ingest/normalize.py` (aggiungi `FIELD_DESCRIPTIONS`), `backend/app/main.py` (include router)
- Create: `backend/app/api/schema.py`
- Test: `backend/tests/test_schema_api.py`

**Interfaces:**
- Consumes: `app.ingest.normalize:FIELD_TYPES`, `FIELD_DESCRIPTIONS`.
- Produces: `GET /schema/fields` → `list[{field: str, type: str, description: str}]`.

- [ ] **Step 1: Scrivi il test — `backend/tests/test_schema_api.py`**

```python
def test_schema_fields_lists_canonical_fields(client):
    resp = client.get("/schema/fields")
    assert resp.status_code == 200
    body = resp.json()
    fields = {f["field"] for f in body}
    assert "author_handle" in fields
    assert "sentiment" in fields
    sample = next(f for f in body if f["field"] == "sentiment")
    assert sample["type"] == "sentiment"
    assert sample["description"]
```

- [ ] **Step 2: Esegui il test (deve fallire)**

Run: `cd backend && pytest tests/test_schema_api.py -v`
Expected: FAIL con 404.

- [ ] **Step 3: Aggiungi `FIELD_DESCRIPTIONS` in `backend/app/ingest/normalize.py`**

Dopo la definizione di `FIELD_TYPES`, aggiungi:
```python
FIELD_DESCRIPTIONS: dict[str, str] = {
    "text": "Testo del post/commento",
    "url": "URL della mention",
    "channel": "Canale/piattaforma (instagram, tiktok, web, …)",
    "source_tool": "Tool di origine dell'export",
    "external_id": "ID esterno della mention nel tool/piattaforma",
    "author_handle": "Handle/username dell'autore",
    "author_name": "Nome visualizzato dell'autore",
    "author_followers": "Numero di follower dell'autore",
    "published_at": "Data/ora di pubblicazione",
    "language": "Lingua del contenuto",
    "media_type": "Tipo di contenuto (post, comment, video, …)",
    "likes": "Numero di like",
    "comments": "Numero di commenti",
    "shares": "Numero di condivisioni/retweet",
    "views": "Numero di visualizzazioni/impression",
    "reach": "Reach/copertura",
    "engagement": "Engagement totale o rate",
    "sentiment": "Sentiment in scala −1..+1",
    "country": "Paese/geo",
}
```

- [ ] **Step 4: Crea `backend/app/api/schema.py`**

```python
from fastapi import APIRouter

from app.ingest.normalize import FIELD_DESCRIPTIONS, FIELD_TYPES

router = APIRouter(tags=["schema"])


@router.get("/schema/fields")
def list_schema_fields() -> list[dict]:
    return [
        {
            "field": field,
            "type": FIELD_TYPES[field],
            "description": FIELD_DESCRIPTIONS.get(field, ""),
        }
        for field in FIELD_TYPES
    ]
```

- [ ] **Step 5: Includi il router in `backend/app/main.py`**

Aggiungi `schema` all'import dei router e l'`include_router`:
```python
from app.api import projects, ingest, mentions, schema
...
app.include_router(schema.router)
```

- [ ] **Step 6: Esegui il test (deve passare)**

Run: `cd backend && pytest tests/test_schema_api.py -v`
Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add backend/app/ingest/normalize.py backend/app/api/schema.py backend/app/main.py backend/tests/test_schema_api.py
git commit -m "feat: endpoint GET /schema/fields con descrizioni dei campi canonici"
```

---

## Task 9: Modelli `MappingTemplate` + estensione `datasets` + migration

**Files:**
- Create: `backend/app/models/mapping_template.py`, `backend/tests/test_models_m2.py`, `backend/alembic/versions/<rev>_m2_engine.py`
- Modify: `backend/app/models/dataset.py`, `backend/app/models/__init__.py`
- Test: `backend/tests/test_models_m2.py`, `backend/tests/test_migration.py` (resta verde — un solo head)

**Interfaces:**
- Consumes: `app.db:Base`.
- Produces:
  - `MappingTemplate(id, fingerprint:str unique, source_tool:str|None, mapping:dict, sample_headers:list, times_used:int, created_at, updated_at)`.
  - `Dataset` con campi aggiunti: `upload_id:str|None`, `fingerprint:str|None`, `mapping:dict|None`, `warnings:list|None`, `file_format:str|None`, `encoding:str|None`, `delimiter:str|None`, `granularity:str|None`, `staging_path:str|None`. `status` default resta `"done"` ma accetta `preview|done|skipped|failed`.

- [ ] **Step 1: Scrivi il test — `backend/tests/test_models_m2.py`**

```python
from sqlalchemy.orm import sessionmaker

from app.models import Dataset, MappingTemplate, Project


def test_mapping_template_roundtrip(db_engine):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        tpl = MappingTemplate(
            fingerprint="abc123",
            source_tool="Brandwatch",
            mapping={"Author": "author_handle"},
            sample_headers=["author", "message"],
        )
        s.add(tpl)
        s.commit()
        loaded = s.query(MappingTemplate).one()
        assert loaded.fingerprint == "abc123"
        assert loaded.mapping == {"Author": "author_handle"}
        assert loaded.times_used == 0


def test_dataset_has_m2_fields(db_engine):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        project = Project(name="P")
        s.add(project)
        s.flush()
        ds = Dataset(
            project_id=project.id,
            filename="a.csv",
            status="preview",
            upload_id="u1",
            fingerprint="fp",
            mapping={"A": "text"},
            warnings=["w"],
            file_format="csv",
            encoding="utf-8",
            delimiter=",",
            granularity="mention",
            staging_path="/tmp/u1/a.csv",
        )
        s.add(ds)
        s.commit()
        loaded = s.query(Dataset).one()
        assert loaded.status == "preview"
        assert loaded.upload_id == "u1"
        assert loaded.granularity == "mention"
```

- [ ] **Step 2: Esegui il test (deve fallire)**

Run: `cd backend && pytest tests/test_models_m2.py -v`
Expected: FAIL con `ImportError: cannot import name 'MappingTemplate'`.

- [ ] **Step 3: Crea `backend/app/models/mapping_template.py`**

```python
from datetime import datetime

from sqlalchemy import DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from app.db import Base


class MappingTemplate(Base):
    __tablename__ = "mapping_templates"

    id: Mapped[int] = mapped_column(primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    source_tool: Mapped[str | None] = mapped_column(String(128), default=None)
    mapping: Mapped[dict] = mapped_column(JSON)
    sample_headers: Mapped[list | None] = mapped_column(JSON, default=None)
    times_used: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None, onupdate=func.now()
    )
```

- [ ] **Step 4: Estendi `backend/app/models/dataset.py`**

Aggiungi gli import necessari (`JSON`) e i campi. Il file diventa:
```python
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from app.db import Base


class Dataset(Base):
    __tablename__ = "datasets"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    filename: Mapped[str] = mapped_column(String(512))
    source_tool: Mapped[str | None] = mapped_column(String(128), default=None)
    rows_total: Mapped[int] = mapped_column(Integer, default=0)
    rows_ok: Mapped[int] = mapped_column(Integer, default=0)
    rows_skipped: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(32), default="done")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # M2: motore auto-adattivo
    upload_id: Mapped[str | None] = mapped_column(String(64), default=None, index=True)
    fingerprint: Mapped[str | None] = mapped_column(String(64), default=None)
    mapping: Mapped[dict | None] = mapped_column(JSON, default=None)
    warnings: Mapped[list | None] = mapped_column(JSON, default=None)
    file_format: Mapped[str | None] = mapped_column(String(16), default=None)
    encoding: Mapped[str | None] = mapped_column(String(32), default=None)
    delimiter: Mapped[str | None] = mapped_column(String(8), default=None)
    granularity: Mapped[str | None] = mapped_column(String(16), default=None)
    staging_path: Mapped[str | None] = mapped_column(String(1024), default=None)
```

- [ ] **Step 5: Registra il modello in `backend/app/models/__init__.py`**

```python
from app.models.project import Project
from app.models.dataset import Dataset
from app.models.mention import Mention
from app.models.mapping_template import MappingTemplate

__all__ = ["Project", "Dataset", "Mention", "MappingTemplate"]
```

- [ ] **Step 6: Esegui il test modelli (deve passare)**

Run: `cd backend && pytest tests/test_models_m2.py -v`
Expected: PASS (SQLite ricrea lo schema dai modelli via `conftest`).

- [ ] **Step 7: Genera la migration Alembic**

Con Postgres attivo (`docker compose up -d db`) e `DATABASE_URL` che punta al db:
```bash
cd backend && source .venv/bin/activate
DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/research_insight \
  alembic revision --autogenerate -m "m2 engine: mapping_templates + datasets fields"
```
Se Postgres non è disponibile, **scrivi a mano** `backend/alembic/versions/<rev>_m2_engine.py` con `down_revision = "4dc7ba6550c1"` e:
- `op.create_table("mapping_templates", ...)` con le colonne del modello (id PK; `fingerprint` String(64) unique index; `source_tool` String(128); `mapping` JSON not null; `sample_headers` JSON; `times_used` Integer default 0; `created_at` DateTime server_default now; `updated_at` DateTime nullable).
- `op.add_column("datasets", ...)` per: `upload_id` String(64), `fingerprint` String(64), `mapping` JSON, `warnings` JSON, `file_format` String(16), `encoding` String(32), `delimiter` String(8), `granularity` String(16), `staging_path` String(1024); più `op.create_index("ix_datasets_upload_id", "datasets", ["upload_id"])`.
- `downgrade()` speculare (`drop_index`, `drop_column` ×9, `drop_table`).

- [ ] **Step 8: Verifica un solo head e (se Postgres) applica**

Run: `cd backend && pytest tests/test_migration.py -v`
Expected: `test_single_head_revision PASSED`.
Se Postgres attivo: `alembic upgrade head` senza errori.

- [ ] **Step 9: Commit**

```bash
git add backend/app/models/ backend/alembic/versions/ backend/tests/test_models_m2.py
git commit -m "feat: modello MappingTemplate, datasets esteso e migration M2"
```

---

## Task 10: Schemi Pydantic ingest + endpoint `preview`

**Files:**
- Create: `backend/app/schemas/ingest.py`
- Modify: `backend/app/api/ingest.py` (riscrittura), `backend/app/main.py` (già include `ingest.router`), `backend/tests/conftest.py` (fixture suggester), `backend/tests/test_ingest_api.py` (rimuovi vecchio)
- Test: `backend/tests/test_ingest_preview_api.py`

**Interfaces:**
- Consumes: `app.ingest.extract`, `app.ingest.classify`, `app.ingest.fingerprint`, `app.ingest.mapping`, `app.ingest.ai.mapping_suggest`, `app.models`, `app.config:settings`, `app.db:get_db`.
- Produces:
  - Pydantic: `ColumnProposalOut`, `FilePreview`, `IngestPreview`, `ConfirmFileItem`, `ConfirmPayload`, `IngestResultItem`, `IngestResults`.
  - `get_mapping_suggester()` dependency (override nei test).
  - `POST /projects/{project_id}/ingest/preview` → `IngestPreview`.

- [ ] **Step 1: Crea `backend/app/schemas/ingest.py`**

```python
from pydantic import BaseModel


class ColumnProposalOut(BaseModel):
    column: str
    canonical_field: str | None
    confidence: float
    source: str


class FilePreview(BaseModel):
    dataset_id: int
    filename: str
    file_format: str | None
    encoding: str | None
    delimiter: str | None
    granularity: str
    fingerprint: str
    source_tool: str | None
    will_skip: bool
    proposed_mapping: list[ColumnProposalOut]
    sample_rows: list[dict]
    warnings: list[str]


class IngestPreview(BaseModel):
    upload_id: str
    files: list[FilePreview]


class ConfirmFileItem(BaseModel):
    dataset_id: int
    mapping: dict[str, str]
    source_tool: str | None = None


class ConfirmPayload(BaseModel):
    upload_id: str
    files: list[ConfirmFileItem]


class IngestResultItem(BaseModel):
    dataset_id: int
    filename: str
    status: str
    rows_total: int
    rows_ok: int
    rows_skipped: int
    warnings: list[str]


class IngestResults(BaseModel):
    results: list[IngestResultItem]
```

- [ ] **Step 2: Aggiungi la fixture in `backend/tests/conftest.py`**

Dopo la fixture `client`, aggiungi un override del suggester (deterministico). In testa al file aggiungi gli import e definisci la fixture, poi modifica `client` per applicare l'override:
```python
from app.ingest.ai.mapping_suggest import FakeMappingSuggester
from app.api.ingest import get_mapping_suggester


@pytest.fixture
def fake_suggester():
    # Mappa di default usata dai test che hanno colonne non risolte dall'euristica.
    return FakeMappingSuggester({})
```
E dentro `client`, dopo `app.dependency_overrides[get_db] = override_get_db`, aggiungi:
```python
    app.dependency_overrides[get_mapping_suggester] = lambda: FakeMappingSuggester({})
```
> Nota: i test che vogliono un suggerimento AI specifico costruiscono il payload con header che l'euristica risolve, oppure passano un `FakeMappingSuggester` dedicato via override locale.

- [ ] **Step 3: Scrivi il test — `backend/tests/test_ingest_preview_api.py`**

```python
import io


def test_preview_returns_proposed_mapping(client):
    project = client.post("/projects", json={"name": "Brand X"}).json()
    csv_bytes = b"Author,Message,Likes,Date\n@joe,love it,5,2026-05-01\n"
    resp = client.post(
        f"/projects/{project['id']}/ingest/preview",
        files={"files": ("export.csv", io.BytesIO(csv_bytes), "text/csv")},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["upload_id"]
    assert len(body["files"]) == 1
    fp = body["files"][0]
    assert fp["granularity"] == "mention"
    assert fp["will_skip"] is False
    mapping = {c["column"]: c["canonical_field"] for c in fp["proposed_mapping"]}
    assert mapping["Author"] == "author_handle"
    assert mapping["Message"] == "text"
    assert fp["dataset_id"] > 0


def test_preview_flags_aggregate_file_as_skip(client):
    project = client.post("/projects", json={"name": "Agg"}).json()
    csv_bytes = b"Date,Volume,Reach,Share of Voice\n2026-05-01,100,9000,0.3\n"
    resp = client.post(
        f"/projects/{project['id']}/ingest/preview",
        files={"files": ("daily.csv", io.BytesIO(csv_bytes), "text/csv")},
    )
    fp = resp.json()["files"][0]
    assert fp["granularity"] == "aggregate"
    assert fp["will_skip"] is True
```

- [ ] **Step 4: Riscrivi `backend/app/api/ingest.py` (parte preview)**

```python
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.ingest.ai.mapping_suggest import LiteLLMMappingSuggester, MappingSuggester
from app.ingest.classify import classify
from app.ingest.extract import extract_files, read_dataframe
from app.ingest.fingerprint import fingerprint as compute_fingerprint
from app.ingest.mapping import propose_mapping
from app.models import Dataset, MappingTemplate, Project
from app.schemas.ingest import (
    ColumnProposalOut,
    FilePreview,
    IngestPreview,
)

router = APIRouter(tags=["ingest"])


def get_mapping_suggester() -> MappingSuggester:
    return LiteLLMMappingSuggester()


@router.post("/projects/{project_id}/ingest/preview", response_model=IngestPreview)
def ingest_preview(
    project_id: int,
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
    suggester: MappingSuggester = Depends(get_mapping_suggester),
) -> IngestPreview:
    if db.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")

    upload_id = uuid.uuid4().hex
    staging_dir = str(Path(settings.staging_dir) / upload_id)
    uploads = [(f.filename or "upload", f.file.read()) for f in files]
    extracted = extract_files(uploads, staging_dir)

    previews: list[FilePreview] = []
    for ef in extracted:
        try:
            df = read_dataframe(ef)
        except Exception as exc:  # noqa: BLE001 - file rotto: non bloccare gli altri
            ds = Dataset(
                project_id=project_id, filename=ef.filename, status="failed",
                upload_id=upload_id, staging_path=ef.staging_path,
                file_format=ef.file_format, encoding=ef.encoding, delimiter=ef.delimiter,
                warnings=[f"Lettura fallita: {exc}"],
            )
            db.add(ds)
            db.flush()
            previews.append(FilePreview(
                dataset_id=ds.id, filename=ef.filename, file_format=ef.file_format,
                encoding=ef.encoding, delimiter=ef.delimiter, granularity="mention",
                fingerprint="", source_tool=None, will_skip=True,
                proposed_mapping=[], sample_rows=[], warnings=ds.warnings,
            ))
            continue

        headers = df.columns
        sample_rows = df.head(5).to_dicts()
        granularity, reason = classify(headers, sample_rows)
        fp = compute_fingerprint(headers)
        template_row = (
            db.query(MappingTemplate).filter(MappingTemplate.fingerprint == fp).first()
        )
        template = template_row.mapping if template_row else None
        source_tool = template_row.source_tool if template_row else None
        proposals = propose_mapping(headers, sample_rows, template=template, suggester=suggester)
        will_skip = granularity == "aggregate"
        warnings = [] if not will_skip else [f"File aggregato ({reason}) — supportato in M3"]

        ds = Dataset(
            project_id=project_id, filename=ef.filename,
            status="preview", upload_id=upload_id, fingerprint=fp,
            file_format=ef.file_format, encoding=ef.encoding, delimiter=ef.delimiter,
            granularity=granularity, staging_path=ef.staging_path, warnings=warnings,
            source_tool=source_tool,
        )
        db.add(ds)
        db.flush()
        previews.append(FilePreview(
            dataset_id=ds.id, filename=ef.filename, file_format=ef.file_format,
            encoding=ef.encoding, delimiter=ef.delimiter, granularity=granularity,
            fingerprint=fp, source_tool=source_tool, will_skip=will_skip,
            proposed_mapping=[
                ColumnProposalOut(column=p.column, canonical_field=p.canonical_field,
                                  confidence=p.confidence, source=p.source)
                for p in proposals
            ],
            sample_rows=sample_rows, warnings=warnings,
        ))

    db.commit()
    return IngestPreview(upload_id=upload_id, files=previews)
```

- [ ] **Step 5: Rimuovi il vecchio test/endpoint M1**

Elimina `backend/tests/test_ingest_api.py` (sostituito dai test preview/confirm):
```bash
git rm backend/tests/test_ingest_api.py
```
> L'endpoint `POST .../ingest/csv` non viene riscritto in `ingest.py`: è intenzionalmente rimosso.

- [ ] **Step 6: Esegui i test preview (devono passare)**

Run: `cd backend && pytest tests/test_ingest_preview_api.py -v`
Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add backend/app/schemas/ingest.py backend/app/api/ingest.py backend/tests/conftest.py backend/tests/test_ingest_preview_api.py
git rm backend/tests/test_ingest_api.py
git commit -m "feat: endpoint ingest/preview a due fasi (sniffing, fingerprint, mapping proposto)"
```

---

## Task 11: Endpoint `confirm` (scrittura, dedup, template)

**Files:**
- Modify: `backend/app/api/ingest.py` (aggiungi `confirm`)
- Test: `backend/tests/test_ingest_confirm_api.py`

**Interfaces:**
- Consumes: tutto da Task 10 + `app.ingest.normalize:normalize_dataframe, FIELD_TYPES`, `app.ingest.dedup:dedup, dedup_key`, `app.ingest.extract:ExtractedFile, read_dataframe`, `app.models:Mention`.
- Produces: `POST /projects/{project_id}/ingest/confirm` → `IngestResults`.

- [ ] **Step 1: Scrivi il test — `backend/tests/test_ingest_confirm_api.py`**

```python
import io


def _preview(client, project_id, name, content):
    return client.post(
        f"/projects/{project_id}/ingest/preview",
        files={"files": (name, io.BytesIO(content), "text/csv")},
    ).json()


def test_confirm_writes_mentions_and_saves_template(client):
    project = client.post("/projects", json={"name": "Brand X"}).json()
    csv = b"Author,Message,Sentiment,Likes,Date\n@joe,love it,positive,5,2026-05-01\n@ann,hate it,negative,0,2026-05-02\n"
    preview = _preview(client, project["id"], "export.csv", csv)
    fp = preview["files"][0]
    mapping = {c["column"]: c["canonical_field"] for c in fp["proposed_mapping"] if c["canonical_field"]}

    resp = client.post(
        f"/projects/{project['id']}/ingest/confirm",
        json={"upload_id": preview["upload_id"],
              "files": [{"dataset_id": fp["dataset_id"], "mapping": mapping, "source_tool": "Brandwatch"}]},
    )
    assert resp.status_code == 200
    result = resp.json()["results"][0]
    assert result["status"] == "done"
    assert result["rows_ok"] == 2

    mentions = client.get(f"/projects/{project['id']}/mentions").json()
    assert {m["author_handle"] for m in mentions} == {"@joe", "@ann"}

    # Secondo upload con stesso fingerprint → mapping proposto da template
    preview2 = _preview(client, project["id"], "export.csv", csv)
    sources = {c["source"] for c in preview2["files"][0]["proposed_mapping"] if c["canonical_field"]}
    assert "template" in sources


def test_confirm_skips_aggregate_file(client):
    project = client.post("/projects", json={"name": "Agg"}).json()
    csv = b"Date,Volume,Reach,Share of Voice\n2026-05-01,100,9000,0.3\n"
    preview = _preview(client, project["id"], "daily.csv", csv)
    fp = preview["files"][0]
    resp = client.post(
        f"/projects/{project['id']}/ingest/confirm",
        json={"upload_id": preview["upload_id"],
              "files": [{"dataset_id": fp["dataset_id"], "mapping": {}}]},
    )
    assert resp.json()["results"][0]["status"] == "skipped"


def test_confirm_dedups_against_existing(client):
    project = client.post("/projects", json={"name": "Dedup"}).json()
    csv = b"ExtId,Message\nX1,hello\nX1,dup\n"
    preview = _preview(client, project["id"], "d.csv", csv)
    fp = preview["files"][0]
    mapping = {"ExtId": "external_id", "Message": "text"}
    resp = client.post(
        f"/projects/{project['id']}/ingest/confirm",
        json={"upload_id": preview["upload_id"],
              "files": [{"dataset_id": fp["dataset_id"], "mapping": mapping}]},
    )
    result = resp.json()["results"][0]
    assert result["rows_ok"] == 1
    assert result["rows_skipped"] == 1
```

- [ ] **Step 2: Esegui il test (deve fallire)**

Run: `cd backend && pytest tests/test_ingest_confirm_api.py -v`
Expected: FAIL con 404/405 (route confirm assente).

- [ ] **Step 3: Aggiungi `confirm` a `backend/app/api/ingest.py`**

Aggiungi gli import in testa:
```python
import shutil

from sqlalchemy import select

from app.ingest.dedup import dedup, dedup_key
from app.ingest.extract import ExtractedFile, read_dataframe
from app.ingest.normalize import FIELD_TYPES, normalize_dataframe
from app.models import Mention
from app.schemas.ingest import ConfirmPayload, IngestResultItem, IngestResults
```
E in coda al file la route:
```python
@router.post("/projects/{project_id}/ingest/confirm", response_model=IngestResults)
def ingest_confirm(
    project_id: int,
    payload: ConfirmPayload,
    db: Session = Depends(get_db),
) -> IngestResults:
    if db.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")

    canonical_keys = set(FIELD_TYPES)
    results: list[IngestResultItem] = []

    for item in payload.files:
        ds = db.get(Dataset, item.dataset_id)
        if ds is None or ds.project_id != project_id or ds.upload_id != payload.upload_id:
            raise HTTPException(status_code=404, detail="Dataset not found for upload")

        if ds.granularity == "aggregate":
            ds.status = "skipped"
            db.add(ds)
            results.append(IngestResultItem(
                dataset_id=ds.id, filename=ds.filename, status="skipped",
                rows_total=0, rows_ok=0, rows_skipped=0,
                warnings=ds.warnings or [],
            ))
            continue

        ef = ExtractedFile(
            filename=ds.filename, file_format=ds.file_format or "csv",
            encoding=ds.encoding, delimiter=ds.delimiter,
            staging_path=ds.staging_path or "",
        )
        try:
            df = read_dataframe(ef)
            records = normalize_dataframe(df, item.mapping)
        except Exception as exc:  # noqa: BLE001
            ds.status = "failed"
            ds.warnings = (ds.warnings or []) + [f"Normalizzazione fallita: {exc}"]
            db.add(ds)
            results.append(IngestResultItem(
                dataset_id=ds.id, filename=ds.filename, status="failed",
                rows_total=0, rows_ok=0, rows_skipped=0, warnings=ds.warnings,
            ))
            continue

        valid = [r for r in records if any(r.get(k) is not None for k in canonical_keys)]
        invalid_count = len(records) - len(valid)

        existing_keys = set()
        for (ext_id, url) in db.execute(
            select(Mention.external_id, Mention.url).where(Mention.project_id == project_id)
        ):
            if ext_id:
                existing_keys.add(f"ext:{ext_id}")
            elif url:
                existing_keys.add(f"url:{url}")

        kept, dup_count = dedup(valid, existing_keys)
        for record in kept:
            fields = {k: v for k, v in record.items() if k in canonical_keys}
            db.add(Mention(project_id=project_id, dataset_id=ds.id, raw=record["raw"], **fields))

        ds.status = "done"
        ds.mapping = item.mapping
        ds.source_tool = item.source_tool or ds.source_tool
        ds.rows_total = len(records)
        ds.rows_ok = len(kept)
        ds.rows_skipped = invalid_count + dup_count
        ds.warnings = (ds.warnings or []) + (
            [f"{invalid_count} righe non valide"] if invalid_count else []
        ) + ([f"{dup_count} duplicati"] if dup_count else [])
        db.add(ds)

        if ds.fingerprint:
            tpl = db.query(MappingTemplate).filter(
                MappingTemplate.fingerprint == ds.fingerprint
            ).first()
            if tpl is None:
                tpl = MappingTemplate(
                    fingerprint=ds.fingerprint, source_tool=item.source_tool,
                    mapping=item.mapping, sample_headers=list(item.mapping.keys()),
                    times_used=1,
                )
                db.add(tpl)
            else:
                tpl.mapping = item.mapping
                tpl.source_tool = item.source_tool or tpl.source_tool
                tpl.times_used += 1
                db.add(tpl)

        results.append(IngestResultItem(
            dataset_id=ds.id, filename=ds.filename, status="done",
            rows_total=ds.rows_total, rows_ok=ds.rows_ok, rows_skipped=ds.rows_skipped,
            warnings=ds.warnings or [],
        ))

    db.commit()

    # Cleanup staging dell'upload
    staging_root = Path(settings.staging_dir) / payload.upload_id
    shutil.rmtree(staging_root, ignore_errors=True)
    for ds_id in [i.dataset_id for i in payload.files]:
        ds = db.get(Dataset, ds_id)
        if ds is not None:
            ds.staging_path = None
            db.add(ds)
    db.commit()

    return IngestResults(results=results)
```

- [ ] **Step 4: Esegui il test (deve passare)**

Run: `cd backend && pytest tests/test_ingest_confirm_api.py -v`
Expected: PASS (3 test).

- [ ] **Step 5: Esegui l'intera suite backend**

Run: `cd backend && pytest -q`
Expected: tutti verdi (config, fingerprint, classify, dedup, mapping_suggest, mapping, extract, schema, models_m2, preview, confirm, health, models, normalize, projects, mentions, migration).

- [ ] **Step 6: Commit**

```bash
git add backend/app/api/ingest.py backend/tests/test_ingest_confirm_api.py
git commit -m "feat: endpoint ingest/confirm — scrittura mentions, dedup, salvataggio template"
```

---

## Task 12: Frontend — API client e wizard (Upload + MappingReview)

**Files:**
- Modify: `frontend/src/api.ts`, `frontend/src/components/UploadPanel.tsx`, `frontend/src/App.tsx`, `frontend/src/api.test.ts`
- Create: `frontend/src/components/MappingReview.tsx`

**Interfaces:**
- Consumes: backend `POST /projects/{id}/ingest/preview`, `POST /projects/{id}/ingest/confirm`, `GET /schema/fields`.
- Produces: `api.ts` esporta `previewIngest`, `confirmIngest`, `getSchemaFields` + tipi `SchemaField`, `ColumnProposal`, `FilePreview`, `IngestPreview`, `ConfirmPayload`, `IngestResultItem`.

- [ ] **Step 1: Estendi `frontend/src/api.ts`**

Aggiungi in coda (mantieni `Project`, `Mention`, `listProjects`, `createProject`, `listMentions` di M1; **rimuovi** `IngestResult`/`ingestCsv` di M1):
```typescript
export interface SchemaField {
  field: string;
  type: string;
  description: string;
}

export interface ColumnProposal {
  column: string;
  canonical_field: string | null;
  confidence: number;
  source: string;
}

export interface FilePreview {
  dataset_id: number;
  filename: string;
  file_format: string | null;
  encoding: string | null;
  delimiter: string | null;
  granularity: string;
  fingerprint: string;
  source_tool: string | null;
  will_skip: boolean;
  proposed_mapping: ColumnProposal[];
  sample_rows: Record<string, unknown>[];
  warnings: string[];
}

export interface IngestPreview {
  upload_id: string;
  files: FilePreview[];
}

export interface IngestResultItem {
  dataset_id: number;
  filename: string;
  status: string;
  rows_total: number;
  rows_ok: number;
  rows_skipped: number;
  warnings: string[];
}

export async function getSchemaFields(): Promise<SchemaField[]> {
  const r = await fetch(`${BASE}/schema/fields`);
  if (!r.ok) throw new Error(`getSchemaFields failed: ${r.status}`);
  return r.json();
}

export async function previewIngest(projectId: number, files: File[]): Promise<IngestPreview> {
  const form = new FormData();
  files.forEach((f) => form.append("files", f));
  const r = await fetch(`${BASE}/projects/${projectId}/ingest/preview`, { method: "POST", body: form });
  if (!r.ok) throw new Error(`previewIngest failed: ${r.status}`);
  return r.json();
}

export interface ConfirmFileItem {
  dataset_id: number;
  mapping: Record<string, string>;
  source_tool?: string | null;
}

export async function confirmIngest(
  projectId: number,
  uploadId: string,
  files: ConfirmFileItem[],
): Promise<{ results: IngestResultItem[] }> {
  const r = await fetch(`${BASE}/projects/${projectId}/ingest/confirm`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ upload_id: uploadId, files }),
  });
  if (!r.ok) throw new Error(`confirmIngest failed: ${r.status}`);
  return r.json();
}
```

- [ ] **Step 2: Aggiorna `frontend/src/api.test.ts`**

Sostituisci il test M1 (che usava `createProject`) mantenendone uno valido e aggiungendo `previewIngest`:
```typescript
import { afterEach, expect, test, vi } from "vitest";
import { createProject, previewIngest } from "./api";
import type { Project, IngestPreview } from "./api";

afterEach(() => vi.restoreAllMocks());

test("createProject posts name and returns the project", async () => {
  const fake: Project = { id: 1, name: "Brand X", description: null, created_at: "2026-06-21T00:00:00Z" };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 201, headers: { "Content-Type": "application/json" } }),
  );
  const result = await createProject("Brand X");
  expect(result.name).toBe("Brand X");
  expect(spy).toHaveBeenCalledWith("/api/projects", expect.objectContaining({ method: "POST" }));
});

test("previewIngest posts files and returns a preview", async () => {
  const fake: IngestPreview = { upload_id: "u1", files: [] };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  const file = new File(["Author,Message\n@joe,hi"], "e.csv", { type: "text/csv" });
  const result = await previewIngest(7, [file]);
  expect(result.upload_id).toBe("u1");
  expect(spy).toHaveBeenCalledWith("/api/projects/7/ingest/preview", expect.objectContaining({ method: "POST" }));
});
```

- [ ] **Step 3: Esegui i test frontend (devono passare)**

Run: `cd frontend && npm run test`
Expected: 2 test PASS.

- [ ] **Step 4: Crea `frontend/src/components/MappingReview.tsx`**

```typescript
import { useEffect, useState } from "react";
import {
  ConfirmFileItem,
  FilePreview,
  IngestPreview,
  IngestResultItem,
  SchemaField,
  confirmIngest,
  getSchemaFields,
} from "../api";

export function MappingReview({
  projectId,
  preview,
  onDone,
}: {
  projectId: number;
  preview: IngestPreview;
  onDone: () => void;
}) {
  const [fields, setFields] = useState<SchemaField[]>([]);
  const [maps, setMaps] = useState<Record<number, Record<string, string>>>(() => {
    const initial: Record<number, Record<string, string>> = {};
    for (const f of preview.files) {
      initial[f.dataset_id] = {};
      for (const c of f.proposed_mapping) {
        if (c.canonical_field) initial[f.dataset_id][c.column] = c.canonical_field;
      }
    }
    return initial;
  });
  const [results, setResults] = useState<IngestResultItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getSchemaFields().then(setFields).catch(() => setFields([]));
  }, []);

  function setField(datasetId: number, column: string, field: string) {
    setMaps((prev) => {
      const next = { ...prev, [datasetId]: { ...prev[datasetId] } };
      if (field) next[datasetId][column] = field;
      else delete next[datasetId][column];
      return next;
    });
  }

  async function handleConfirm() {
    setError(null);
    const items: ConfirmFileItem[] = preview.files.map((f) => ({
      dataset_id: f.dataset_id,
      mapping: maps[f.dataset_id] ?? {},
      source_tool: f.source_tool,
    }));
    try {
      const r = await confirmIngest(projectId, preview.upload_id, items);
      setResults(r.results);
      onDone();
    } catch (e) {
      setError(String(e));
    }
  }

  if (results) {
    return (
      <div className="p-4 border rounded-lg">
        <h2 className="font-semibold mb-2">Esito import</h2>
        <ul className="space-y-1 text-sm">
          {results.map((r) => (
            <li key={r.dataset_id}>
              <span className="font-mono">{r.filename}</span>: {r.status} — OK {r.rows_ok}/{r.rows_total}
              {r.rows_skipped ? ` (scartate ${r.rows_skipped})` : ""}
            </li>
          ))}
        </ul>
      </div>
    );
  }

  return (
    <div className="p-4 border rounded-lg space-y-6">
      <h2 className="font-semibold">Conferma mapping</h2>
      {preview.files.map((f: FilePreview) => (
        <div key={f.dataset_id} className="border rounded p-3">
          <div className="flex items-center justify-between mb-2">
            <span className="font-mono text-sm">{f.filename}</span>
            <span className={`text-xs px-2 py-0.5 rounded ${f.will_skip ? "bg-yellow-100 text-yellow-800" : "bg-gray-100"}`}>
              {f.granularity}{f.will_skip ? " — saltato" : ""}
            </span>
          </div>
          {f.warnings.map((w, i) => (
            <p key={i} className="text-yellow-700 text-xs mb-1">{w}</p>
          ))}
          {!f.will_skip && (
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left border-b">
                  <th className="py-1 pr-3">Colonna</th>
                  <th className="py-1 pr-3">Campo canonico</th>
                  <th className="py-1 pr-3">Conf.</th>
                  <th className="py-1 pr-3">Fonte</th>
                </tr>
              </thead>
              <tbody>
                {f.proposed_mapping.map((c) => (
                  <tr key={c.column} className="border-b">
                    <td className="py-1 pr-3 font-mono">{c.column}</td>
                    <td className="py-1 pr-3">
                      <select
                        className="border rounded px-1 py-0.5"
                        value={maps[f.dataset_id]?.[c.column] ?? ""}
                        onChange={(e) => setField(f.dataset_id, c.column, e.target.value)}
                      >
                        <option value="">(ignora)</option>
                        {fields.map((sf) => (
                          <option key={sf.field} value={sf.field}>{sf.field}</option>
                        ))}
                      </select>
                    </td>
                    <td className="py-1 pr-3">{c.confidence ? c.confidence.toFixed(2) : ""}</td>
                    <td className="py-1 pr-3">
                      <span className="text-xs px-1.5 py-0.5 rounded bg-gray-100">{c.source}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      ))}
      {error && <p className="text-red-600">{error}</p>}
      <button className="bg-black text-white px-3 py-1 rounded" onClick={handleConfirm}>
        Conferma e importa
      </button>
    </div>
  );
}
```

- [ ] **Step 5: Riscrivi `frontend/src/components/UploadPanel.tsx`**

```typescript
import { useState } from "react";
import { IngestPreview, previewIngest } from "../api";

export function UploadPanel({
  projectId,
  onPreview,
}: {
  projectId: number;
  onPreview: (preview: IngestPreview) => void;
}) {
  const [files, setFiles] = useState<File[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleUpload() {
    setError(null);
    if (files.length === 0) {
      setError("Seleziona uno o più file (CSV/Excel/zip)");
      return;
    }
    setLoading(true);
    try {
      const preview = await previewIngest(projectId, files);
      onPreview(preview);
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="p-4 border rounded-lg">
      <h2 className="font-semibold mb-2">Carica file</h2>
      <input
        type="file"
        accept=".csv,.tsv,.xlsx,.zip"
        multiple
        onChange={(e) => setFiles(Array.from(e.target.files ?? []))}
        className="mb-2"
      />
      <button
        className="bg-black text-white px-3 py-1 rounded disabled:opacity-50"
        onClick={handleUpload}
        disabled={loading}
      >
        {loading ? "Analisi…" : "Analizza"}
      </button>
      {error && <p className="text-red-600 mt-2">{error}</p>}
    </div>
  );
}
```

- [ ] **Step 6: Aggiorna `frontend/src/App.tsx`**

```typescript
import { useState } from "react";
import { IngestPreview } from "./api";
import { ProjectsPanel } from "./components/ProjectsPanel";
import { UploadPanel } from "./components/UploadPanel";
import { MappingReview } from "./components/MappingReview";
import { MentionsTable } from "./components/MentionsTable";

export default function App() {
  const [projectId, setProjectId] = useState<number | null>(null);
  const [preview, setPreview] = useState<IngestPreview | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  return (
    <div className="max-w-5xl mx-auto p-6 space-y-4">
      <h1 className="text-2xl font-bold">Research.Insight</h1>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <ProjectsPanel
          selectedId={projectId}
          onSelect={(id) => {
            setProjectId(id);
            setPreview(null);
          }}
        />
        <div className="md:col-span-2 space-y-4">
          {projectId === null ? (
            <p className="text-gray-500">Seleziona o crea un progetto per iniziare.</p>
          ) : preview ? (
            <MappingReview
              projectId={projectId}
              preview={preview}
              onDone={() => {
                setPreview(null);
                setReloadKey((k) => k + 1);
              }}
            />
          ) : (
            <>
              <UploadPanel projectId={projectId} onPreview={setPreview} />
              <MentionsTable projectId={projectId} reloadKey={reloadKey} />
            </>
          )}
        </div>
      </div>
    </div>
  );
}
```

- [ ] **Step 7: Verifica build + test frontend**

Run:
```bash
cd frontend && npm run test && npm run build
```
Expected: test PASS, build senza errori TypeScript.

- [ ] **Step 8: Commit**

```bash
git add frontend/src/
git commit -m "feat: frontend wizard upload multi-file → review mapping → conferma"
```

---

## Task 13: docker-compose, docs ed e2e

**Files:**
- Modify: `docker-compose.yml` (env LLM/staging per backend), `CLAUDE.md`, `README.md`

**Interfaces:**
- Consumes: l'intero stack M2.
- Produces: stack avviabile + verifica e2e del flusso a due fasi.

- [ ] **Step 1: Aggiungi le env LLM/staging al backend in `docker-compose.yml`**

Nel servizio `backend`, sotto `environment:`, aggiungi:
```yaml
      LLM_MODEL: ${LLM_MODEL:-anthropic/claude-sonnet-4-6}
      ANTHROPIC_API_KEY: ${ANTHROPIC_API_KEY:-}
      OPENAI_API_KEY: ${OPENAI_API_KEY:-}
      STAGING_DIR: /app/.staging
```

- [ ] **Step 2: Avvia lo stack pulito e applica la migration**

Run:
```bash
docker compose down -v
docker compose -f docker-compose.yml -f docker-compose.verify.yml up --build -d db backend
sleep 10 && curl -s http://localhost:8001/health
```
Expected: log backend con `alembic upgrade head` (revisione M2) e `{"status":"ok"}`.

- [ ] **Step 3: Verifica e2e API del flusso a due fasi (senza LLM, euristica)**

Run (porta 8001):
```bash
PID=$(curl -s -X POST http://localhost:8001/projects -H 'Content-Type: application/json' -d '{"name":"Brand X"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["id"])')
printf 'Author,Message,Sentiment,Likes,Date\n@joe,love it,positive,5,2026-05-01\n@ann,hate it,negative,0,2026-05-02\n' > /tmp/m2.csv
PREVIEW=$(curl -s -X POST "http://localhost:8001/projects/$PID/ingest/preview" -F "files=@/tmp/m2.csv;type=text/csv")
echo "$PREVIEW" | python3 -m json.tool
```
Expected: `granularity=mention`, mapping proposto con `Author→author_handle`, `Message→text`, ecc.; `will_skip=false`.

- [ ] **Step 4: Conferma e verifica le mentions**

Costruisci il payload `confirm` dal preview (upload_id + dataset_id + mapping) e verifica che le mentions vengano scritte. Documenta l'esito (rows_ok=2).

- [ ] **Step 5: Verifica e2e browser (Playwright)**

Con frontend avviato verso il backend di verifica, guida il browser: crea progetto → carica `m2.csv` → **schermata review mapping** con i suggerimenti dell'euristica → "Conferma e importa" → tabella mentions con 2 righe. Cattura screenshot. *(Se è presente una chiave provider, ripeti caricando colonne con header insoliti per esercitare il fallback LLM.)*

- [ ] **Step 6: Aggiorna `CLAUDE.md`**

Nella riga Roadmap, segna M2 come completato e aggiorna la nota motore:
```markdown
- **Motore ingest (M2):** `backend/app/ingest/` — extract/sniffing, classify, fingerprint, mapping (template→euristica→LLM via LiteLLM), dedup. Flusso a due fasi `preview`/`confirm`. Mapping LLM dietro `MappingSuggester` (mockato nei test).
- **Roadmap:** M3 analytics+indici (+ metrics_daily, enrichment, job async), M4 output.
```

- [ ] **Step 7: Aggiorna `README.md`**

Aggiorna la sezione walking skeleton: ora l'ingest è multi-file (CSV/Excel/zip) con mapping assistito e conferma. Indica le env LLM opzionali.

- [ ] **Step 8: Commit**

```bash
git add docker-compose.yml CLAUDE.md README.md
git commit -m "chore: env LLM/staging in compose, docs M2 e verifica e2e del flusso a due fasi"
```

---

## Self-Review (completata in fase di planning)

- **Copertura spec M2:** ingest multi-file/zip/Excel ✅ (Task 7, 12) · sniffing encoding/delimitatore ✅ (Task 7) · classificazione granularità + skip aggregati ✅ (Task 3, 10, 11) · fingerprint ✅ (Task 2) · mapping 3 livelli template→euristica→LLM ✅ (Task 5, 6) · layer multi-provider LiteLLM configurabile ✅ (Task 1, 5) · flusso due fasi preview/confirm ✅ (Task 10, 11) · staging per upload_id + cleanup ✅ (Task 10, 11) · dedup ✅ (Task 4, 11) · salvataggio/riuso template ✅ (Task 11, testato dal secondo upload) · `mapping_templates` + `datasets` esteso + migration ✅ (Task 9) · UI wizard ✅ (Task 12) · `GET /schema/fields` ✅ (Task 8) · testing TDD + mock LLM + e2e ✅ (tutti i task + Task 13). Enrichment, job async, `metrics_daily`: **fuori scope** per design (M3).
- **Rimozione `ingest/csv` M1:** gestita (Task 10 Step 5 rimuove endpoint e test).
- **Placeholder scan:** nessun TBD/TODO; ogni step di codice contiene codice completo. La migration (Task 9 Step 7) ha fallback esplicito hand-written se Postgres non è disponibile.
- **Coerenza tipi/firme:** `ColumnProposal` (dataclass) ↔ `ColumnProposalOut` (pydantic) campi allineati; `propose_mapping(headers, sample_rows, *, template, suggester)` usato identico in Task 10; `MappingSuggester.suggest(headers, sample_rows, unresolved)` coerente tra Task 5/6/10; `ExtractedFile` ricostruito in confirm (Task 11) con gli stessi campi di Task 7; `read_dataframe`/`normalize_dataframe`/`dedup`/`FIELD_TYPES` nomi coerenti; tipi frontend `IngestPreview`/`FilePreview`/`ColumnProposal`/`IngestResultItem` allineati alle risposte API.

## Note per l'esecuzione

- I test backend girano su SQLite; il runtime reale è Postgres. Tutti i tipi nuovi sono portabili (`JSON`, non `JSONB`).
- L'override del `MappingSuggester` nei test (`get_mapping_suggester` → `FakeMappingSuggester`) garantisce determinismo: **nessuna chiamata LLM reale** in pytest.
- In fase di implementazione del layer LLM, consultare la skill `claude-api` per confermare l'id modello Anthropic corrente e i parametri (il default `anthropic/claude-sonnet-4-6` è configurabile via `LLM_MODEL`).
- Eseguire i task in ordine: il flusso `confirm` (Task 11) dipende dal `preview` (Task 10) e dai moduli puri (Task 2–7).

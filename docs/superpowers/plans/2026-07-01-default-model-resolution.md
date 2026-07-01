# Default-model org-aware — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Risolvere il default LLM dal provider CONFIGURATO dell'org (non dall'env globale) così che le feature senza `model` esplicito (peak-summary, future) non facciano 502; errore chiaro (409) se l'org non ha alcun provider.

**Architecture:** Helper condiviso `resolve_default_model(db, org_id)` in `app/ai/models.py`, applicato nel funnel `complete()` e riusato da `/ai/models.default` e dal metadato temi. Eccezione di dominio `NoProviderConfiguredError` mappata a 409 da un exception handler globale; gli endpoint feature la ri-sollevano prima del loro `except Exception → 502`.

**Tech Stack:** FastAPI, SQLAlchemy, LiteLLM, pytest (SQLite in-memory).

## Global Constraints
- Solo backend; nessuna migrazione DB; frontend invariato (nessun test frontend nuovo).
- Auto-default bilanciato/economico per provider: `anthropic→anthropic/claude-sonnet-4-6`, `openai→openai/gpt-4o-mini`, `gemini→gemini/gemini-2.5-flash`, `openrouter→openrouter/deepseek/deepseek-chat` (tutti già in `CURATED_MODELS`).
- Priorità provider: `[anthropic, openai, gemini, openrouter]`.
- `resolve_default_model`: se il provider di `settings.llm_model` è tra i `configured_providers` dell'org → ritorna `settings.llm_model`; altrimenti primo provider per priorità → suo default; se **zero provider** → solleva `NoProviderConfiguredError`.
- Import cycle: `models`↔`keys` già gestito lazy — `resolve_default_model` importa `configured_providers` LAZY dentro la funzione; `complete()` importa `resolve_default_model` LAZY.
- Errore org senza provider = **HTTP 409**, detail ESATTO: `Nessuna chiave LLM configurata per l'organizzazione: aggiungine una in Impostazioni.`
- `model` esplicito passato dall'utente → comportamento invariato (nessuna risoluzione).
- Verifica backend: `backend/.venv/bin/python -m pytest` (SQLite locale). Smoke Postgres NON necessario (nessun SQL/GROUP BY nuovo).
- Trailer commit ESATTO: `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

## File Structure
- `backend/app/ai/models.py` — aggiunge `NoProviderConfiguredError`, `PROVIDER_DEFAULT_MODEL`, `_PROVIDER_PRIORITY`, `resolve_default_model` (Task 1).
- `backend/app/ingest/ai/llm.py` — funnel org-aware (Task 2).
- `backend/app/ai/peak_summary.py` — usa il funnel (Task 2).
- `backend/app/main.py` — handler 409 (Task 2).
- `backend/app/api/{output,ask,themes,analytics}.py` — re-raise + /ai/models default + metadato temi (Task 2).
- `backend/tests/test_default_model.py` — test unit + funnel + endpoint (Task 1 crea, Task 2 estende).

---

### Task 1: helper `resolve_default_model` + unit test

**Files:**
- Modify: `backend/app/ai/models.py`
- Test: `backend/tests/test_default_model.py` (create)

**Interfaces:**
- Produces: `class NoProviderConfiguredError(Exception)`; `PROVIDER_DEFAULT_MODEL: dict[str,str]`; `resolve_default_model(db, org_id) -> str` (solleva `NoProviderConfiguredError` se l'org non ha provider).

- [ ] **Step 1: scrivi il test** — crea `backend/tests/test_default_model.py`:
```python
import pytest
from sqlalchemy.orm import sessionmaker

from app.ai.models import resolve_default_model, NoProviderConfiguredError
from app.config import settings
from app.models import ProviderKey

_ENV_KEYS = ["ANTHROPIC_API_KEY", "OPENAI_API_KEY", "OPENROUTER_API_KEY", "GEMINI_API_KEY"]


def _base(monkeypatch):
    # ambiente ermetico: nessuna env key + default globale noto (anthropic)
    for k in _ENV_KEYS:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(settings, "llm_model", "anthropic/claude-sonnet-4-6")


def _add_key(session, org_id, provider):
    # configured_providers fa solo un existence-check → nessuna cifratura reale serve
    session.add(ProviderKey(org_id=org_id, provider=provider, encrypted_key="x"))
    session.commit()


def test_keeps_global_default_when_its_provider_configured(db_engine, db_org_id, monkeypatch):
    _base(monkeypatch)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        _add_key(s, db_org_id, "anthropic")
        assert resolve_default_model(s, db_org_id) == "anthropic/claude-sonnet-4-6"


def test_picks_openrouter_default_when_only_openrouter(db_engine, db_org_id, monkeypatch):
    _base(monkeypatch)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        _add_key(s, db_org_id, "openrouter")
        assert resolve_default_model(s, db_org_id) == "openrouter/deepseek/deepseek-chat"


def test_picks_by_priority_when_multiple(db_engine, db_org_id, monkeypatch):
    _base(monkeypatch)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        _add_key(s, db_org_id, "openrouter")
        _add_key(s, db_org_id, "openai")
        # priorità [anthropic, openai, gemini, openrouter] → openai vince su openrouter
        assert resolve_default_model(s, db_org_id) == "openai/gpt-4o-mini"


def test_raises_when_no_provider(db_engine, db_org_id, monkeypatch):
    _base(monkeypatch)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        with pytest.raises(NoProviderConfiguredError):
            resolve_default_model(s, db_org_id)
```

- [ ] **Step 2: esegui → fallisce**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_default_model.py -q`
Expected: FAIL (ImportError: cannot import name `resolve_default_model`/`NoProviderConfiguredError`).

- [ ] **Step 3: implementa** — sostituisci l'INTERO `backend/app/ai/models.py` con:
```python
from __future__ import annotations

from typing import TYPE_CHECKING

from app.config import settings

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

CURATED_MODELS: list[dict] = [
    {"id": "anthropic/claude-opus-4-8", "label": "Opus 4.8 · risultati migliori", "tier": "top", "provider": "anthropic"},
    {"id": "openai/gpt-4o", "label": "GPT-4o · alta qualità", "tier": "top", "provider": "openai"},
    {"id": "anthropic/claude-sonnet-4-6", "label": "Sonnet 4.6 · bilanciato", "tier": "balanced", "provider": "anthropic"},
    {"id": "anthropic/claude-haiku-4-5-20251001", "label": "Haiku 4.5 · veloce/economico", "tier": "cheap", "provider": "anthropic"},
    {"id": "openai/gpt-4o-mini", "label": "GPT-4o mini · economico", "tier": "cheap", "provider": "openai"},
    {"id": "gemini/gemini-2.5-flash", "label": "Gemini 2.5 Flash · economico/veloce", "tier": "cheap", "provider": "gemini"},
    {"id": "openrouter/deepseek/deepseek-chat", "label": "DeepSeek V3 · ottimo qualità/prezzo", "tier": "cheap", "provider": "openrouter"},
    {"id": "openrouter/meta-llama/llama-3.3-70b-instruct", "label": "Llama 3.3 70B · open, economico", "tier": "cheap", "provider": "openrouter"},
]

PROVIDER_ENV = {
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
    "gemini": "GEMINI_API_KEY",
}

# Default bilanciato/economico per provider (usato quando il provider del default
# globale non è configurato per l'org). Tutti presenti in CURATED_MODELS.
PROVIDER_DEFAULT_MODEL = {
    "anthropic": "anthropic/claude-sonnet-4-6",
    "openai": "openai/gpt-4o-mini",
    "gemini": "gemini/gemini-2.5-flash",
    "openrouter": "openrouter/deepseek/deepseek-chat",
}

_PROVIDER_PRIORITY = ["anthropic", "openai", "gemini", "openrouter"]


class NoProviderConfiguredError(Exception):
    """L'organizzazione non ha alcun provider LLM configurato (né DB né env)."""


def available_models(db: "Session", org_id: int) -> list[dict]:
    # Un modello compare se il suo provider ha una chiave configurata (DB o env) per questa org.
    # Import lazy per evitare il ciclo models <-> keys.
    from app.security.keys import configured_providers

    provs = configured_providers(db, org_id)
    return [m for m in CURATED_MODELS if m["provider"] in provs]


def resolve_default_model(db: "Session", org_id: int) -> str:
    """Modello di default usabile per l'org.

    Se il provider del default globale (`settings.llm_model`) è configurato per
    l'org lo mantiene; altrimenti sceglie il modello bilanciato del primo provider
    configurato per priorità. Solleva NoProviderConfiguredError se l'org non ha
    alcun provider (né DB né env)."""
    from app.security.keys import configured_providers  # lazy: evita ciclo models <-> keys

    provs = configured_providers(db, org_id)
    if not provs:
        raise NoProviderConfiguredError()
    default_provider = settings.llm_model.split("/")[0]
    if default_provider in provs:
        return settings.llm_model
    for prov in _PROVIDER_PRIORITY:
        if prov in provs:
            return PROVIDER_DEFAULT_MODEL[prov]
    return settings.llm_model  # difensivo: provs ⊆ PROVIDER_ENV ⊆ priority
```

- [ ] **Step 4: esegui → passa**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_default_model.py -q`
Expected: PASS (4 test).

- [ ] **Step 5: Commit**
```bash
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight
git add backend/app/ai/models.py backend/tests/test_default_model.py
git commit -m "$(printf 'feat(llm): resolve_default_model org-aware + NoProviderConfiguredError\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

### Task 2: wiring (funnel + handler 409 + endpoint) + test

**Files:**
- Modify: `backend/app/ingest/ai/llm.py`
- Modify: `backend/app/ai/peak_summary.py`
- Modify: `backend/app/main.py`
- Modify: `backend/app/api/output.py`
- Modify: `backend/app/api/ask.py`
- Modify: `backend/app/api/themes.py`
- Modify: `backend/app/api/analytics.py`
- Test: `backend/tests/test_default_model.py` (append)

**Interfaces:**
- Consumes: `resolve_default_model(db, org_id) -> str`, `NoProviderConfiguredError` (Task 1).

- [ ] **Step 1: scrivi i test** — APPENDI a `backend/tests/test_default_model.py` (riusa `_base`, `_ENV_KEYS` già presenti):
```python
from types import SimpleNamespace
from datetime import datetime, timezone

from app.ingest.ai.llm import complete
from app.models import Project, Mention


def _fake_completion(captured):
    def _c(**kwargs):
        captured.update(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="ok"))])
    return _c


def test_complete_uses_org_default_when_model_none(db_engine, db_org_id, monkeypatch):
    _base(monkeypatch)
    monkeypatch.setenv("OPENROUTER_API_KEY", "k")   # unico provider dell'org (via env)
    captured = {}
    monkeypatch.setattr("litellm.completion", _fake_completion(captured))
    S = sessionmaker(bind=db_engine)
    with S() as s:
        out = complete([{"role": "user", "content": "hi"}], model=None, db=s, org_id=db_org_id)
    assert out == "ok"
    assert captured["model"] == "openrouter/deepseek/deepseek-chat"


def test_complete_falls_back_to_settings_without_org(monkeypatch):
    _base(monkeypatch)
    captured = {}
    monkeypatch.setattr("litellm.completion", _fake_completion(captured))
    out = complete([{"role": "user", "content": "hi"}], model=None)   # niente db/org
    assert out == "ok"
    assert captured["model"] == "anthropic/claude-sonnet-4-6"


def _seed_week(db_engine, org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="P409", org_id=org_id); s.add(p); s.flush()
        for i in range(3):
            s.add(Mention(project_id=p.id, text=f"colazione {i}", channel="twitter",
                          published_at=datetime(2026, 1, 7, 12, i, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def test_peak_summary_no_provider_returns_409(client, db_engine, db_org_id, monkeypatch):
    # peak-summary usa il generatore REALE (il fixture client non lo sovrascrive);
    # senza chiavi resolve_default_model solleva PRIMA di litellm → nessuna rete.
    _base(monkeypatch)
    pid = _seed_week(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/peak-summary", params={"week_start": "2026-01-05"})
    assert r.status_code == 409
    assert "Nessuna chiave LLM" in r.json()["detail"]


def test_ai_models_default_reflects_org_provider(client, monkeypatch):
    _base(monkeypatch)
    monkeypatch.setenv("OPENROUTER_API_KEY", "k")
    body = client.get("/ai/models").json()
    assert body["default"] == "openrouter/deepseek/deepseek-chat"
```

- [ ] **Step 2: esegui → falliscono**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_default_model.py -q`
Expected: FAIL — `test_complete_uses_org_default_when_model_none` (oggi usa `settings.llm_model`), `test_peak_summary_no_provider_returns_409` (oggi 502), `test_ai_models_default_reflects_org_provider` (oggi ritorna `settings.llm_model` = anthropic).

- [ ] **Step 3: funnel org-aware** — in `backend/app/ingest/ai/llm.py`, sostituisci:
```python
    chosen = model or settings.llm_model
```
con:
```python
    chosen = model
    if chosen is None:
        if db is not None and org_id is not None:
            from app.ai.models import resolve_default_model  # lazy: evita ciclo llm <-> models
            chosen = resolve_default_model(db, org_id)
        else:
            chosen = settings.llm_model
```

- [ ] **Step 4: peak-summary usa il funnel** — in `backend/app/ai/peak_summary.py`:
  1. Riga 45, sostituisci:
```python
        out = complete(messages, model=model or settings.llm_model, db=db, org_id=org_id)
```
con:
```python
        out = complete(messages, model=model, db=db, org_id=org_id)
```
  2. Rimuovi l'import ora inutilizzato (riga 3): elimina `from app.config import settings`.

- [ ] **Step 5: handler globale 409** — in `backend/app/main.py`:
  1. Aggiungi in cima, insieme agli altri import:
```python
from starlette.requests import Request
from app.ai.models import NoProviderConfiguredError
```
  2. Dopo la riga `install_exception_handlers(app)`, aggiungi:
```python
@app.exception_handler(NoProviderConfiguredError)
async def _no_provider_configured(request: Request, exc: NoProviderConfiguredError):
    rid = getattr(request.state, "request_id", None)
    return JSONResponse(
        status_code=409,
        content={"detail": "Nessuna chiave LLM configurata per l'organizzazione: aggiungine una in Impostazioni.",
                 "request_id": rid},
        headers={"X-Request-ID": rid} if rid else None,
    )
```
(`JSONResponse` è già importato da `starlette.responses`. Un handler per la classe specifica ha precedenza sul catch-all `Exception` via MRO.)

- [ ] **Step 6: `/ai/models` default org-aware + insight re-raise** — in `backend/app/api/output.py`:
  1. Riga 6, sostituisci l'import:
```python
from app.ai.models import available_models
```
con:
```python
from app.ai.models import available_models, resolve_default_model, NoProviderConfiguredError
```
  2. Rimuovi l'import ora inutilizzato (riga 9): elimina `from app.config import settings`.
  3. Sostituisci il corpo di `ai_models` (righe 24-26):
```python
def ai_models(db: Session = Depends(get_db),
              ctx: AuthCtx = Depends(get_current_user)) -> dict:
    return {"default": settings.llm_model, "models": available_models(db, ctx.org_id)}
```
con:
```python
def ai_models(db: Session = Depends(get_db),
              ctx: AuthCtx = Depends(get_current_user)) -> dict:
    try:
        default = resolve_default_model(db, ctx.org_id)
    except NoProviderConfiguredError:
        default = None
    return {"default": default, "models": available_models(db, ctx.org_id)}
```
  4. Nel `generate_insight`, il blocco (righe ~69-73):
```python
        try:
            content = generator.generate(build_digest(rows, config), model=model,
                                         db=db, org_id=ctx.org_id)
        except Exception:
            raise HTTPException(status_code=502, detail="Generazione insight non riuscita (LLM non disponibile o errore).")
```
diventa (aggiungi la clausola specifica PRIMA di `except Exception`):
```python
        try:
            content = generator.generate(build_digest(rows, config), model=model,
                                         db=db, org_id=ctx.org_id)
        except NoProviderConfiguredError:
            raise
        except Exception:
            raise HTTPException(status_code=502, detail="Generazione insight non riuscita (LLM non disponibile o errore).")
```

- [ ] **Step 7: ask re-raise (×2)** — in `backend/app/api/ask.py`:
  1. Aggiungi l'import (con gli altri, es. dopo `from app.ai.ask import ...`):
```python
from app.ai.models import NoProviderConfiguredError
```
  2. Blocco estrazione (righe ~109-113):
```python
    try:
        raw = generator.extract_filter(payload.question, channels, date_min, date_max,
                                       model=payload.model, db=db, org_id=ctx.org_id)
    except Exception:
        raise HTTPException(status_code=502, detail="Estrazione filtro non riuscita (LLM non disponibile o errore).")
```
diventa:
```python
    try:
        raw = generator.extract_filter(payload.question, channels, date_min, date_max,
                                       model=payload.model, db=db, org_id=ctx.org_id)
    except NoProviderConfiguredError:
        raise
    except Exception:
        raise HTTPException(status_code=502, detail="Estrazione filtro non riuscita (LLM non disponibile o errore).")
```
  3. Blocco risposta (righe ~126-130):
```python
    try:
        answer = generator.answer(payload.question, qa_context, model=payload.model,
                                  db=db, org_id=ctx.org_id)
    except Exception:
        raise HTTPException(status_code=502, detail="Risposta non riuscita (LLM non disponibile o errore).")
```
diventa:
```python
    try:
        answer = generator.answer(payload.question, qa_context, model=payload.model,
                                  db=db, org_id=ctx.org_id)
    except NoProviderConfiguredError:
        raise
    except Exception:
        raise HTTPException(status_code=502, detail="Risposta non riuscita (LLM non disponibile o errore).")
```

- [ ] **Step 8: themes re-raise + metadato accurato** — in `backend/app/api/themes.py`:
  1. Riga 8, sostituisci l'import:
```python
from app.config import settings
```
con:
```python
from app.ai.models import resolve_default_model, NoProviderConfiguredError
from app.config import settings
```
  2. Blocco generate (righe ~46-49):
```python
    try:
        taxonomy = generator.generate(sample, model=model, db=db, org_id=ctx.org_id)
    except Exception:
        raise HTTPException(status_code=502, detail="Generazione temi non riuscita (LLM non disponibile o errore).")
```
diventa:
```python
    try:
        taxonomy = generator.generate(sample, model=model, db=db, org_id=ctx.org_id)
    except NoProviderConfiguredError:
        raise
    except Exception:
        raise HTTPException(status_code=502, detail="Generazione temi non riuscita (LLM non disponibile o errore).")
```
  3. Metadato modello (riga ~52-53). Sostituisci:
```python
    row = ProjectThemes(project_id=project_id, themes=taxonomy,
                        sample_size=len(sample), model=model or settings.llm_model)
```
con (registra il default org-aware quando possibile, con fallback che preserva il comportamento storico — necessario perché col Fake generator nei test l'org non ha provider):
```python
    try:
        used_model = model or resolve_default_model(db, ctx.org_id)
    except NoProviderConfiguredError:
        used_model = model or settings.llm_model
    row = ProjectThemes(project_id=project_id, themes=taxonomy,
                        sample_size=len(sample), model=used_model)
```
(`settings` resta usato dal fallback → NON rimuovere il suo import.)

- [ ] **Step 9: peak-summary re-raise** — in `backend/app/api/analytics.py`:
  1. Aggiungi l'import (con gli altri `from app.ai...`, es. dopo la riga `from app.ai.peak_summary import ...`):
```python
from app.ai.models import NoProviderConfiguredError
```
  2. Blocco peak-summary (righe ~213-218):
```python
    try:
        summary = generator.generate(theme=theme, mentions=rows, model=model,
                                     db=db, org_id=ctx.org_id)
    except Exception:
        raise HTTPException(status_code=502,
                            detail="Sintesi del picco non riuscita (LLM non disponibile o errore).")
```
diventa:
```python
    try:
        summary = generator.generate(theme=theme, mentions=rows, model=model,
                                     db=db, org_id=ctx.org_id)
    except NoProviderConfiguredError:
        raise
    except Exception:
        raise HTTPException(status_code=502,
                            detail="Sintesi del picco non riuscita (LLM non disponibile o errore).")
```

- [ ] **Step 10: esegui i nuovi test → passano**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_default_model.py -q`
Expected: PASS (8 test totali).

- [ ] **Step 11: suite backend intera → verde (nessuna regressione)**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest -q`
Expected: PASS. In particolare restano verdi `tests/test_ai_models_api.py` (default anthropic quando la sua env key c'è; `models==[]` senza key), i test insight/ask/themes/peak-summary esistenti (usano Fake generator → non passano da `complete()` → nessun 409 spurio), `tests/test_peak_summary_api.py`.

- [ ] **Step 12: Commit**
```bash
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight
git add backend/app/ingest/ai/llm.py backend/app/ai/peak_summary.py backend/app/main.py backend/app/api/output.py backend/app/api/ask.py backend/app/api/themes.py backend/app/api/analytics.py backend/tests/test_default_model.py
git commit -m "$(printf 'feat(llm): default org-aware nel funnel + 409 se org senza provider\n\nComplete() risolve il default dal provider configurato dell org; peak-summary\nusa il funnel; /ai/models.default org-aware (None se nessun provider); gli\nendpoint feature ri-sollevano NoProviderConfiguredError -> handler globale 409.\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

## Self-Review (compilata)
**Spec coverage:** helper+mappa+eccezione → Task 1; funnel `complete()` → Task 2 Step 3; peak-summary via funnel → Step 4; handler 409 → Step 5; `/ai/models.default` org-aware con degrado a None → Step 6; insight/ask/themes/peak-summary re-raise → Step 6/7/8/9; metadato temi accurato con fallback → Step 8. Rimozione workaround env `LLM_MODEL` = azione di **deploy** (file untracked `docker-compose.local8002.yml`), eseguita in fase di finishing/deploy, NON nel branch (fuori dai task, annotata qui).

**Placeholder scan:** nessun TBD/vago; ogni step ha codice completo e comandi con output atteso.

**Type consistency:** `resolve_default_model(db, org_id) -> str` e `NoProviderConfiguredError` definiti in Task 1 e usati coerentemente in Task 2 (llm/output/ask/themes/analytics/main). `PROVIDER_DEFAULT_MODEL` valori == id in `CURATED_MODELS`. Detail 409 identico in handler e asserzione test ("Nessuna chiave LLM…").

**Rischi:** (a) i test esistenti `/ai/models` restano verdi (test1: anthropic env → default resta Sonnet; test2: asserisce solo `models==[]`). (b) Endpoint 409 testato via peak-summary (generatore reale, non sovrascritto dal fixture `client`) senza rete perché `resolve_default_model` solleva prima di litellm. (c) `ProviderKey(encrypted_key="x")` valido nei test perché `configured_providers` non decifra. (d) metadato temi: fallback try/except evita di rompere il path Fake-generator (org senza provider) e preserva il valore storico. (e) import lazy `resolve_default_model` in `complete()` e `configured_providers` in `resolve_default_model` → nessun ciclo a import-time.

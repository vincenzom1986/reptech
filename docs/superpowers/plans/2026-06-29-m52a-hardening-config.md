# M5.2a — Hardening config/secrets — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Introdurre un flag ambiente `dev|prod` con fail-fast in prod sui segreti, e gateare `dev_link`/secure-cookie sulla modalità prod — senza cambiare il comportamento locale (default `dev`).

**Architecture:** `APP_ENV` in `config.py` (+ `is_prod`/`cookie_secure` properties); `config_check.validate_runtime_config` chiamato a import-time in `main.py` (fail-fast in prod su `APP_ENCRYPTION_KEY`/`SMTP_HOST`); `dev_link` soppresso e cookie `Secure` forzato quando `is_prod`.

**Tech Stack:** FastAPI + pydantic-settings (backend), pytest.

## Global Constraints
- Niente segreti committati. Default `app_env="dev"` → comportamento locale INVARIATO (suite resta verde; i test che si aspettano `dev_link` girano in dev).
- `is_prod` = True SOLO se `app_env.strip().lower() == "prod"`.
- In prod: fail-fast all'avvio se manca `APP_ENCRYPTION_KEY` o `SMTP_HOST`; `dev_link`→None; cookie `Secure`.
- Backend `cd backend && .venv/bin/python -m pytest` (parte da 299 verde). Frontend invariato (nessun cambio).
- Trailer ESATTO: `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.
- NB test: il fixture `client` (conftest) forza `get_current_user`; per testare gli endpoint auth pubblici usare `raw_client`; monkeypatch del singleton `settings` (`from app.config import settings`) impatta tutti i moduli (tutti fanno `from app.config import settings`).

## File Structure
- `backend/app/config.py` — `app_env` + properties `is_prod`/`cookie_secure`.
- `backend/app/config_check.py` (NUOVO) — `validate_runtime_config(settings)`.
- `backend/app/main.py` — chiamata a `validate_runtime_config(settings)` a import-time.
- `backend/app/api/auth.py` — gate `dev_link` (register, password-reset/request) + cookie `Secure` (login, accept-invite via `settings.cookie_secure`).
- `backend/app/api/orgs.py` — gate `dev_link` (invite).
- `backend/.env.example` — documentare `APP_ENV` + nota prod.
- Test: `backend/tests/test_config_check.py`, `backend/tests/test_prod_gating.py` (nuovi).

---

### Task 1: Flag APP_ENV + fail-fast startup validation

**Files:**
- Modify: `backend/app/config.py`
- Create: `backend/app/config_check.py`
- Modify: `backend/app/main.py`
- Modify: `backend/.env.example`
- Test: `backend/tests/test_config_check.py` (nuovo)

**Interfaces:**
- Produces: `settings.app_env` (str, default "dev"); `settings.is_prod` (bool); `settings.cookie_secure` (bool); `validate_runtime_config(settings) -> None` (raise `RuntimeError` in prod se segreti mancanti).

- [ ] **Step 1: Test** — `backend/tests/test_config_check.py`:
```python
import pytest
from types import SimpleNamespace
from app.config_check import validate_runtime_config

def _s(app_env="dev", key=None, smtp=None):
    return SimpleNamespace(
        app_env=app_env,
        is_prod=(app_env.strip().lower() == "prod"),
        app_encryption_key=key, smtp_host=smtp,
    )

def test_dev_never_raises():
    validate_runtime_config(_s("dev"))            # no segreti → ok
    validate_runtime_config(_s("dev", None, None))

def test_prod_missing_key_raises():
    with pytest.raises(RuntimeError, match="APP_ENCRYPTION_KEY"):
        validate_runtime_config(_s("prod", key=None, smtp="smtp.x"))

def test_prod_missing_smtp_raises():
    with pytest.raises(RuntimeError, match="SMTP_HOST"):
        validate_runtime_config(_s("prod", key="k", smtp=None))

def test_prod_complete_ok():
    validate_runtime_config(_s("prod", key="k", smtp="smtp.x"))

def test_real_settings_is_prod():
    from app.config import Settings
    assert Settings(app_env="prod").is_prod is True
    assert Settings(app_env="PROD ").is_prod is True   # strip+lower
    assert Settings(app_env="dev").is_prod is False
    assert Settings().is_prod is False                 # default dev
```

- [ ] **Step 2: Run, expect FAIL** — `cd backend && .venv/bin/python -m pytest tests/test_config_check.py -v` (ImportError config_check).

- [ ] **Step 3: config.py** — aggiungi il campo (dopo `app_base_url`/`smtp_*`, prima della property `cors_origins_list`) e le properties:
```python
    app_env: str = "dev"  # "dev" | "prod"
```
e dopo `cors_origins_list`:
```python
    @property
    def is_prod(self) -> bool:
        return self.app_env.strip().lower() == "prod"

    @property
    def cookie_secure(self) -> bool:
        return self.session_cookie_secure or self.is_prod
```

- [ ] **Step 4: config_check.py** — `backend/app/config_check.py`:
```python
def validate_runtime_config(settings) -> None:
    """Fail-fast in prod: rifiuta l'avvio se i segreti necessari mancano."""
    if not settings.is_prod:
        return
    missing = []
    if not settings.app_encryption_key:
        missing.append("APP_ENCRYPTION_KEY (in prod la chiave Fernet va via env, niente fallback su file)")
    if not settings.smtp_host:
        missing.append("SMTP_HOST (in prod i dev_link sono soppressi: serve SMTP per verify/reset/invito)")
    if missing:
        raise RuntimeError("Config di produzione incompleta:\n- " + "\n- ".join(missing))
```

- [ ] **Step 5: main.py** — dopo `from app.config import settings` (riga ~4) aggiungi:
```python
from app.config_check import validate_runtime_config

validate_runtime_config(settings)
```
(prima di `app = FastAPI(...)`). In dev (default) è no-op → import invariato.

- [ ] **Step 6: .env.example** — aggiungi una riga `APP_ENV=dev` con commento: `# "prod" abilita fail-fast (richiede APP_ENCRYPTION_KEY + SMTP_HOST), sopprime i dev_link, forza il cookie Secure`.

- [ ] **Step 7: Run, expect PASS** — `cd backend && .venv/bin/python -m pytest tests/test_config_check.py -v` + full suite verde (default dev → main importa senza raise).

- [ ] **Step 8: Commit**
```bash
git add backend/app/config.py backend/app/config_check.py backend/app/main.py backend/.env.example backend/tests/test_config_check.py
git commit -m "feat(m5.2a): flag APP_ENV + validate_runtime_config fail-fast in prod"
```

---

### Task 2: Gate dev_link + secure-cookie su is_prod

**Files:**
- Modify: `backend/app/api/auth.py` (register, password-reset/request → dev_link; login, accept-invite → cookie secure)
- Modify: `backend/app/api/orgs.py` (invite → dev_link)
- Test: `backend/tests/test_prod_gating.py` (nuovo)

**Interfaces:**
- Consumes: `settings.is_prod`, `settings.cookie_secure` (Task 1).

- [ ] **Step 1: Test** — `backend/tests/test_prod_gating.py` (usa `raw_client` + monkeypatch del singleton settings):
```python
from app.config import settings

def _register(c, email="a@t.io"):
    return c.post("/auth/register", json={"email": email, "password": "pw12345678", "org_name": "Org"})

def test_devlink_present_in_dev(raw_client):
    r = _register(raw_client, "dev1@t.io")
    assert r.status_code == 200 and r.json()["dev_link"]   # dev: link presente

def test_devlink_suppressed_in_prod(raw_client, monkeypatch):
    monkeypatch.setattr(settings, "app_env", "prod")
    r = _register(raw_client, "prod1@t.io")
    assert r.status_code == 200 and r.json()["dev_link"] is None   # prod: soppresso

def test_password_reset_devlink_suppressed_in_prod(raw_client, monkeypatch):
    _register(raw_client, "u@t.io")
    monkeypatch.setattr(settings, "app_env", "prod")
    r = raw_client.post("/auth/password-reset/request", json={"email": "u@t.io"})
    assert r.status_code == 200 and r.json()["dev_link"] is None

def test_cookie_secure_in_prod(raw_client, monkeypatch):
    # crea utente verificato e fai login → Set-Cookie Secure
    from sqlalchemy.orm import sessionmaker
    from app.models import Organization, User
    from app.security.passwords import hash_password
    # (riusa il pattern dei test auth esistenti per creare un utente verificato nel db del raw_client)
    monkeypatch.setattr(settings, "app_env", "prod")
    # ... login e asserzione che 'secure' sia nel header Set-Cookie
```
> NB: per `test_cookie_secure_in_prod`, crea un utente verificato come fanno i test auth esistenti (vedi `tests/test_auth_api.py`), poi `raw_client.post("/auth/login", ...)` e verifica che l'header `set-cookie` contenga `Secure`. Se ottenere l'header grezzo è scomodo col TestClient, asserisci via `raw_client.cookies` o `response.headers["set-cookie"]`. Adatta al pattern esistente; l'importante è verificare Secure in prod e la sua ASSENZA in dev (aggiungi il caso dev simmetrico).

- [ ] **Step 2: Run, expect FAIL** — `cd backend && .venv/bin/python -m pytest tests/test_prod_gating.py -v` (dev_link non ancora soppresso in prod).

- [ ] **Step 3: auth.py dev_link** — in `register` e in `password-reset/request`, dove si calcola/ritorna `dev_link`, sopprimere in prod. Pattern: dopo aver inviato l'email, `dev_link = email_sender.send(...)`; cambiare in:
```python
    sent = email_sender.send(email, "<oggetto>", link)
    dev_link = None if settings.is_prod else sent
    return {"dev_link": dev_link}
```
(l'invio email avviene comunque; solo il valore ritornato è gateato). Assicurarsi che `settings` sia importato in auth.py (lo è).

- [ ] **Step 4: orgs.py dev_link** — stessa modifica nell'endpoint `invite` (POST /orgs/invitations): `dev_link = None if settings.is_prod else sent`. Importare `settings` se non presente (`from app.config import settings`).

- [ ] **Step 5: auth.py cookie secure** — nei due `response.set_cookie(...)` (login riga ~123, accept-invite riga ~237) cambiare `secure=settings.session_cookie_secure` in `secure=settings.cookie_secure`.

- [ ] **Step 6: Run, expect PASS** — `cd backend && .venv/bin/python -m pytest tests/test_prod_gating.py -v` + full suite verde (i test esistenti che si aspettano `dev_link` presente girano in dev → invariati).

- [ ] **Step 7: Commit**
```bash
git add backend/app/api/auth.py backend/app/api/orgs.py backend/tests/test_prod_gating.py
git commit -m "feat(m5.2a): sopprimi dev_link e forza secure-cookie in prod (chiude I-1)"
```

---

## Self-Review (compilata)
**Spec coverage:** §1 config flag → Task 1 step 3; §2 startup validation → Task 1 step 4-5; §3 dev_link gate → Task 2 step 3-4; §4 secure cookie → Task 2 step 5; §5 crypto invariato (nessun task, corretto); §6 frontend nessun cambio (nessun task, corretto); §7 .env.example → Task 1 step 6. Testing → Task 1 step 1 + Task 2 step 1. Rimandati (rate-limiting, M5.2b/c) NON in alcun task ✓.

**Placeholder scan:** codice completo per config/properties, config_check, main wiring, dev_link gate, cookie. L'unico punto "adatta al pattern esistente" è il `test_cookie_secure_in_prod` (lettura dell'header Set-Cookie col TestClient) — è un'istruzione di test-harness con riferimento a `tests/test_auth_api.py`, non un placeholder di logica; l'asserzione (Secure in prod, assente in dev) è specificata.

**Type consistency:** `app_env` (str), `is_prod`/`cookie_secure` (bool property) coerenti config↔config_check↔auth↔orgs; `validate_runtime_config(settings)` firma coerente main↔test; `settings.cookie_secure` usato nei due set_cookie.

**Rischio #1 (suite verde col default):** `validate_runtime_config` è no-op in dev → l'import di `app.main` nei test non solleva; i test esistenti che asseriscono `dev_link` presente girano in dev (app_env default "dev") → invariati. I nuovi test prod usano monkeypatch del singleton `settings` a runtime (non re-importano main).
**Nota:** `is_prod` legge `app_env` ad ogni accesso (property) → il monkeypatch di `settings.app_env` a runtime è sufficiente per i test (non serve ricostruire Settings).

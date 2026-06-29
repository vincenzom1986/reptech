# M5.2a — Hardening config/secrets — Design

**Data:** 2026-06-29
**Branch:** `m52a-hardening-config` (off `main` @ 54bc46a)
**Parte di:** M5.2 ops-hardening (sotto-progetti: **a) config/secrets** [questo], b) CI+smoke Postgres, c) observability).

## Goal
Indurire la posture di produzione per l'esposizione esterna: introdurre un flag ambiente `dev|prod`, chiudere il finding I-1 (user-enumeration via `dev_link`), e rendere impossibile deployare un prod insicuro/rotto (fail-fast su segreti mancanti). Il comportamento in locale (`dev`) resta invariato.

## Contesto
- `config.py` (`Settings`, pydantic-settings): ha `app_encryption_key: str|None`, `session_cookie_secure: bool=False`, `smtp_host: str|None`, `app_base_url`. **NESSUN flag ambiente** (manca la nozione dev↔prod).
- `email/sender.py`: `ConsoleEmailSender.send` ritorna il `body` come `dev_link`; `SmtpEmailSender.send` ritorna `None`; `get_email_sender()` = SMTP se `smtp_host` else Console.
- `auth.py` register/`password-reset/request` + `orgs.py` invite ritornano `{"dev_link": ...}` (I-1: in console-mode il dev_link rivela l'esistenza dell'email).
- `crypto.py`: chiave Fernet da `app_encryption_key` env → file `backend/.app_key` → genera+persisti (warning).
- `main.py`: `app = FastAPI(...)` a livello modulo, nessun hook lifespan/startup.
- App live locale gira SENZA env di prod → deve continuare a funzionare (default `dev`).

## Decisioni (brainstorming)
1. **Flag `APP_ENV`** (`"dev"|"prod"`, **default `"dev"`**) + `settings.is_prod`.
2. **Fail-fast in prod**: l'avvio fallisce se manca `APP_ENCRYPTION_KEY` **o** `SMTP_HOST`.
3. **Gate prod**: `dev_link` soppresso (→ `null`); secure-cookie forzato.

## Approccio
Flag in config + `validate_runtime_config(settings)` chiamato a **import-time in `main.py`** (uvicorn importa `app.main:app` → check → `RuntimeError` → non parte) → fail-fast effettivo senza lifespan. Gate localizzati su `settings.is_prod`.

---

## Componenti

### 1. Config (`backend/app/config.py`)
- Aggiungi `app_env: str = "dev"` (env `APP_ENV`).
- Proprietà `@property def is_prod(self) -> bool: return self.app_env.strip().lower() == "prod"`.

### 2. Startup validation (`backend/app/config_check.py`, nuovo)
```python
def validate_runtime_config(settings) -> None:
    """Fail-fast in prod: rifiuta l'avvio se i segreti necessari mancano."""
    if not settings.is_prod:
        return
    missing = []
    if not settings.app_encryption_key:
        missing.append("APP_ENCRYPTION_KEY (in prod la chiave Fernet va impostata via env, niente fallback su file)")
    if not settings.smtp_host:
        missing.append("SMTP_HOST (in prod i dev_link sono soppressi: serve SMTP per verify/reset/invito)")
    if missing:
        raise RuntimeError("Config di produzione incompleta:\n- " + "\n- ".join(missing))
```
Chiamata in `main.py` subito dopo l'import di `settings` (a import-time, prima/dopo la creazione di `app`): `from app.config_check import validate_runtime_config; validate_runtime_config(settings)`.

### 3. Gate dev_link (`auth.py` register + password-reset/request; `orgs.py` invite)
- Dove oggi si ritorna `dev_link`, ritornare `None` quando `settings.is_prod`. Helper locale o inline: `dev_link = None if settings.is_prod else email_sender.send(...)`. NB: l'email viene comunque inviata; in prod (SMTP obbligatorio) parte davvero, solo che il link non torna nella response. In dev resta com'è (comodità). Chiude I-1 (in prod nessun segnale di esistenza email).

### 4. Secure cookie forzato in prod (`auth.py` login + accept-invite)
- Il `response.set_cookie(..., secure=...)` usa `secure=(settings.session_cookie_secure or settings.is_prod)` → in prod sempre `Secure`. (Definire un helper `_cookie_secure()` o property `settings.cookie_secure` per DRY tra i due call-site.)

### 5. crypto.py
- Invariato: il fallback-file resta per dev. In prod lo startup-check (comp. 2) fallisce prima di qualunque uso della chiave, quindi il file non viene mai generato in prod. (Nessuna modifica necessaria.)

### 6. Frontend
- Nessun cambio funzionale: le schermate register/reset/accept-invite mostrano il `dev_link` solo se presente; in prod è `null` → non mostrato. Verificare la gestione `null` (già difensiva: `res.dev_link ?? null`).

### 7. Docs
- Aggiornare `backend/.env.example` (se presente) con `APP_ENV`, e nota che in prod servono `APP_ENCRYPTION_KEY` + `SMTP_HOST`.

---

## Data flow (startup)
`uvicorn app.main:app` → import `app.main` → `validate_runtime_config(settings)` → se prod e segreti mancanti: `RuntimeError` (container non parte); altrimenti app creata e router registrati. A runtime: dev_link e cookie-secure decisi da `settings.is_prod`.

## Error handling / edge cases
- `app_env` valori diversi da "prod" (incl. typo) → trattati come non-prod (is_prod solo se esattamente "prod" lowercase) → dev posture. (Documentato; un typo "prod " con spazi è gestito da `.strip()`.)
- dev (default) → `validate_runtime_config` no-op; dev_link presente; cookie secure = config (False); crypto file-fallback. **Locale invariato.**
- prod completo → parte; dev_link null; cookie Secure; chiave da env.
- prod incompleto → non parte (messaggio chiaro con la lista dei mancanti).

## Testing
- `test_config_check.py`: `validate_runtime_config` con `app_env="dev"` → no raise (anche senza key/smtp); `app_env="prod"` senza key → RuntimeError (messaggio cita APP_ENCRYPTION_KEY); prod senza smtp → RuntimeError (cita SMTP_HOST); prod con entrambi → no raise. (Usa un settings fittizio/`SimpleNamespace` o override.)
- `test_auth_devlink_gating.py` (o estendere i test auth esistenti con `raw_client`): in prod (monkeypatch `settings.app_env="prod"` + smtp configurato) register/reset/invite ritornano `dev_link` null; in dev presente.
- Cookie: login in prod → header `Set-Cookie` contiene `Secure`; in dev no. (TestClient + monkeypatch settings.)
- La suite esistente (299→...) NON deve rompersi: il default `dev` mantiene il comportamento attuale (i test che si aspettano `dev_link` presente girano in dev). Backend `.venv/bin/python -m pytest` verde; frontend `npx vitest run` + build verdi.
- NB: niente smoke Postgres qui (nessuna query nuova) — la CI Postgres è M5.2b.

## Scope
**In:** flag `APP_ENV`+`is_prod`; `validate_runtime_config` (fail-fast prod) chiamata da main.py; gate dev_link (auth+orgs) e secure-cookie su is_prod; `.env.example`.
**Rimandato:** rate-limiting login/reset; M5.2b (CI+smoke Postgres); M5.2c (observability); eventuale `crypto.py` raise-in-prod (ridondante con lo startup-check).

## Open questions
Nessuna (flag, default, rigidità prod, gate risolti in brainstorming).

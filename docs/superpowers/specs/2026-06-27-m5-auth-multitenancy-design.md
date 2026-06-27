# M5.1 — Auth + multi-tenancy

**Data:** 2026-06-27
**Branch previsto:** `m5-auth-multitenancy` (off `main` @ `cae1959`)
**Stato:** design approvato in brainstorm, in attesa di review utente → piano
**Contesto:** primo sotto-progetto di **M5 productization** (poi M5.2 hardening ops, M5.3 billing). Abilita la vendita esterna isolando i dati per cliente dietro autenticazione.

## 1. Obiettivo e scope

Trasformare il prodotto da single-user/aperto a **multi-tenant autenticato**: ogni cliente è un'**organizzazione (tenant)** con utenti e ruoli; i dati (progetti, mention, chiavi LLM, …) sono **isolati per org**; gli endpoint sono protetti da login.

**In scope:** modello identità/tenant, auth email+password con sessioni, **enforcement dell'isolamento su TUTTI gli endpoint**, ruoli (owner/admin/member), self-service signup + inviti, email pluggable, migrazione dei dati esistenti, frontend (login/registrazione/verifica/reset + gestione membri + gating).

**Fuori scope (onde successive):** billing/usage metering (M5.3); hardening ops/CI/observability/rate-limit (M5.2); SSO/SAML/MFA/social login; multi-org per utente; ACL per-progetto; Postgres RLS (difesa-in-profondità, dopo).

**Decisioni (brainstorm):** isolamento **`org_id` app-level** (1 DB/schema) · auth **email/password in-app** (passlib/bcrypt) · **Org → membri con ruoli** (owner/admin/member), progetti condivisi nell'org · **self-service signup** + inviti · **email pluggable** (SMTP o token-fallback). Sub-decisioni approvate: **sessioni server-side via cookie httpOnly** (no JWT), **1 utente → 1 org** (MVP), **owner iniziale da env** per la migrazione.

## 2. Modello dati

**Nuove tabelle** (`backend/app/models/`):
- `organizations`: `id` (PK), `name`, `created_at`.
- `users`: `id` (PK), `org_id` (FK→organizations), `email` (univoca **globale**, lower-cased), `password_hash`, `name`, `role` (`owner|admin|member`), `email_verified` (bool, default false), `created_at`. *(MVP: 1 utente → 1 org; multi-org futuro via tabella membership separata.)*
- `invitations`: `id`, `org_id`, `email`, `role`, `token_hash`, `status` (`pending|accepted|revoked`), `created_at`, `expires_at`.
- `auth_tokens`: `id`, `user_id`, `type` (`verify|reset`), `token_hash`, `expires_at`, `used_at` (nullable). *(verifica email + reset password)*
- `sessions`: `id`, `user_id`, `token_hash`, `created_at`, `expires_at`. *(sessione server-side, revocabile)*

**Token sempre salvati come hash** (sha256) — il valore in chiaro vive solo nel cookie/link, mai nel DB.

**Colonna `org_id` aggiunta** (FK→organizations, indicizzata) a: `projects`, `provider_keys`, `mapping_templates`.
- `provider_keys`: la PK passa da `provider` a **composita `(org_id, provider)`** (ogni org ha le sue chiavi).
- `mapping_templates`: `org_id` aggiunto; la unique su `fingerprint` diventa **`(org_id, fingerprint)`** (isolamento: gli header dei file di un cliente non si condividono tra tenant).
- `datasets`/`mentions`/`index_config`/`ai_insights`/`project_themes` **non** cambiano: restano scoped via `project_id` e l'isolamento si verifica sul progetto (vedi §4).

## 3. Auth & sessioni

- **Hash password:** `passlib[bcrypt]` (nuova dipendenza, libreria collaudata). Nessuna "crypto in casa".
- **Sessione:** alla `login` si genera un token opaco casuale (secrets.token_urlsafe), se ne salva l'**hash** in `sessions`, e si setta un **cookie httpOnly, SameSite=Lax, Secure** (Secure attivo dietro HTTPS). Scadenza configurabile (default es. 7 giorni). Logout → elimina la riga `sessions`.
- **Endpoint** (`app/api/auth.py`, prefix `/auth`):
  - `POST /auth/register` `{email, password, org_name}` → crea `Org` + `User`(role=owner, verified=false) → genera token `verify` → invia email (o token-fallback). 409 se email già esistente.
  - `POST /auth/verify` `{token}` → marca `email_verified=true`.
  - `POST /auth/login` `{email, password}` → 401 se credenziali errate; **403 se non verificato** (con messaggio chiaro); altrimenti crea sessione + cookie. Rate-limit di base (M5.2 lo rafforza).
  - `POST /auth/logout` → revoca sessione corrente.
  - `GET /auth/me` → `{user:{id,email,name,role}, org:{id,name}}` (dal cookie; 401 se assente/invalida).
  - `POST /auth/password-reset/request` `{email}` → genera token `reset` + email (sempre 200, no user-enumeration).
  - `POST /auth/password-reset/confirm` `{token, new_password}` → aggiorna hash, invalida le sessioni dell'utente.

## 4. Enforcement dell'isolamento (il cuore)

- **Dependency `get_current_user(request, db) -> AuthCtx`**: legge il cookie di sessione → carica `sessions`→`users` → ritorna `AuthCtx{user, org_id, role}`; **401** se assente/scaduta. È iniettata in tutti gli endpoint protetti.
- **Choke-point universale:** `_require_project(db, project_id)` (oggi in `app/api/analytics.py`) diventa **tenant-aware**: `_require_project(db, project_id, ctx)` carica il progetto **e** verifica `project.org_id == ctx.org_id` → **404** altrimenti (non 403, per non rivelare l'esistenza). **Tutti** gli endpoint che operano su un progetto DEVONO chiamarlo per primo.
  - **Audit di copertura (obbligatorio):** oggi `_require_project` è usato da analytics/ask/output/projects/themes, **ma NON** da `app/api/ingest.py` (`preview`/`confirm` usano `db.get(Project,…)` diretto) né da `app/api/mentions.py`. Questi vanno **instradati** attraverso `_require_project(…, ctx)`. La spec richiede di enumerare e coprire **ogni** endpoint `/projects/{id}/…`: ingest preview/confirm, mentions, analytics summary/wordcloud/indices, index-config GET/PUT, themes generate/get/mentions, insight GET/POST, ask, export csv/xlsx/pptx, projects rename/delete/datasets/dataset-delete.
- **Liste e creazione:** `GET /projects` filtra `WHERE org_id = ctx.org_id`; `POST /projects` setta `org_id = ctx.org_id`.
- **Risorse org-level:** `provider_keys` (settings) e gli endpoint membri/inviti sono scoped a `ctx.org_id`. `keys.resolve_api_key(provider, db)` riceve l'org dal contesto (firma estesa con `org_id`).
- **Endpoint non-progetto e pubblici:** `/auth/*` pubblici; `/health`, `/schema/fields`, `/ai/models` restano pubblici (no dati cliente). Tutto il resto richiede `get_current_user`.

**Ruoli (`require_role`):**

| Azione | owner | admin | member |
|---|---|---|---|
| Usare progetti/dashboard/AI/export | ✓ | ✓ | ✓ |
| Creare/rinominare/eliminare progetti, ingest, eliminare dataset | ✓ | ✓ | ✓ |
| Gestire chiavi LLM (PUT/DELETE/test) | ✓ | ✓ | ✗ |
| Invitare/rimuovere membri, cambiare ruolo | ✓ | ✓ | ✗ |
| (futuro) Billing | ✓ | ✗ | ✗ |

`owner` = l'utente che ha creato l'org (non rimovibile/non declassabile finché unico owner). `require_role("admin")` accetta owner+admin.

## 5. Onboarding, inviti, membri

- **Signup** (§3 `register`): pubblico, crea org + owner.
- **Inviti** (`app/api/orgs.py`, prefix `/orgs`, admin):
  - `POST /orgs/invitations` `{email, role}` → crea `invitation` (pending, scadenza) + email/token. 409 se l'email è già membro.
  - `POST /auth/accept-invite` `{token, name, password}` (pubblico) → crea `User` nell'org dell'invito (verified=true, l'invito vale come verifica) + sessione.
  - `GET /orgs/invitations` (admin) lista pending; `DELETE /orgs/invitations/{id}` revoca.
- **Membri** (admin tranne la lista): `GET /orgs/members` (tutti), `PATCH /orgs/members/{id}` `{role}`, `DELETE /orgs/members/{id}` (rimuove; non l'ultimo owner).

## 6. Email pluggable

- Astrazione `EmailSender` (`app/email/`): `send(to: str, subject: str, body: str) -> str|None` (ritorna il link/token se non spedito davvero).
- **Impl SMTP** (`SmtpEmailSender`): se `SMTP_HOST` configurato (env), spedisce verifica/reset/invito (mail testo+link).
- **Impl fallback** (`ConsoleEmailSender`): se SMTP assente → logga il link e lo **ritorna nella risposta API** (campo `dev_link`) per condivisione manuale (dev/demo). Selezione via factory su env.
- Iniettata via dependency override nei test (nessun invio reale).

## 7. Migrazione dei dati esistenti

Migrazione Alembic (+ uno step dati):
1. Crea le nuove tabelle; aggiunge `org_id` (nullable in fase 1) a projects/provider_keys/mapping_templates; cambia le PK/unique come §2.
2. **Backfill:** crea un'org `"Internal"`; setta `org_id` su tutti i progetti/chiavi/template esistenti = Internal; crea un `User` **owner** con `email=ADMIN_EMAIL`, `password_hash=hash(ADMIN_PASSWORD)` (da env), `email_verified=true`.
3. Rende `org_id` **NOT NULL** dopo il backfill.
- Se `ADMIN_EMAIL/ADMIN_PASSWORD` mancano: la migrazione crea comunque l'org Internal e assegna i dati, ma **non** crea l'owner (loggando un avviso) → l'owner si crea via `register` (e si riassegna l'org "Internal" manualmente, oppure si registra una nuova org e si ignora Internal). Documentato.

## 8. Frontend

- **Gating** (`App.tsx`): all'avvio chiama `GET /auth/me`; se 401 → mostra le schermate **auth** (Login / Registrazione / Verifica / Reset / Accetta-invito via token in URL); se autenticato → l'app attuale (sidebar/sezioni) con il contesto utente/org/ruolo disponibile.
- **Schermate auth** (`components/auth/`): form login, registrazione (email/password/nome org), richiesta+conferma reset, verifica (token da link), accetta-invito. In assenza di SMTP, mostrare il `dev_link` restituito (solo dev) per proseguire.
- **Impostazioni**: nuova scheda **Membri** (admin: lista membri con ruolo, invita per email+ruolo, rimuovi, cambia ruolo; mostra inviti pending) accanto alle chiavi LLM (ora per-org). La scheda **Membri e la gestione chiavi sono visibili solo a owner/admin**; per il `member` sono nascoste.
- **Sidebar/Topbar**: nome utente + org + **Logout**; rimosso/configurabile il watermark "· interno". ProjectSwitcher invariato (il backend già filtra per org).
- `api.ts`: client per `/auth/*`, `/orgs/*`; gestione 401 globale (→ redirect a login).

## 9. Config / secrets

- `SESSION_COOKIE_NAME`, `SESSION_TTL_DAYS`, `SESSION_COOKIE_SECURE` (env; Secure in prod).
- `ADMIN_EMAIL`, `ADMIN_PASSWORD` (bootstrap owner della migrazione).
- `SMTP_HOST/PORT/USER/PASSWORD/FROM` (opzionali; assenti → email-fallback).
- `APP_BASE_URL` (per costruire i link di verifica/reset/invito).
- Aggiornare `.env.example` con tutte le nuove variabili (chiude un gap dell'audit).

## 10. Testing

- **Isolamento cross-tenant (headline):** seed 2 org con 1 progetto ciascuna; l'utente di org A che chiama **ogni** endpoint `/projects/{B}/…` ottiene **404**; `GET /projects` ritorna solo i propri; le chiavi LLM di A non sono visibili a B. Test parametrizzato sull'elenco completo degli endpoint protetti (incl. ingest e mentions).
- **Auth flows:** register→verify→login; login non-verificato→403; password errata→401; reset request/confirm (e invalidazione sessioni); logout.
- **Ruoli:** member non può PUT chiavi / invitare / gestire membri (403); admin/owner sì; non si rimuove l'ultimo owner.
- **Inviti:** invito→accept crea utente nell'org giusta (verified); invito scaduto/revocato→errore.
- **Email pluggable:** con SMTP assente, i flussi ritornano `dev_link`; con `FakeEmailSender` override nei test.
- **Migrazione:** dopo il backfill, i progetti/chiavi esistenti hanno `org_id`=Internal e l'owner da env può fare login.
- **Frontend (vitest/build):** gating (non auth → login), client `/auth`, gestione membri; build pulita.
- I test backend esistenti (~232) vanno adattati: ora richiedono un utente/sessione + org. Il `conftest` introdurrà fixture `auth_client`/`org`/`user` che creano un'org e una sessione, così i test esistenti girano dentro un tenant. **Questo tocca quasi tutti i test** — è il costo strutturale dell'introduzione dell'auth, messo in conto.

## 11. Fasatura (per il piano)

Sottosistema ampio → un'unica spec, ma il piano sarà **fasato** e ogni fase verificabile:
1. **Modelli + migrazione + bootstrap** (org/user/session/token/invitation; org_id sulle tabelle; backfill Internal+owner).
2. **Auth core + sessioni** (passlib, EmailSender, `/auth/register|verify|login|logout|me|reset`, `get_current_user`).
3. **Enforcement tenancy + ruoli** (`_require_project` tenant-aware + **copertura di tutti gli endpoint** + `/projects` filtrato + provider_keys per-org + `require_role`). Qui si adattano i test esistenti (fixture auth nel conftest).
4. **Inviti + membri** (`/orgs/*`, accept-invite).
5. **Frontend** (gating + schermate auth + scheda Membri + 401 handling).

## 12. Note di metodo / rischi

- **Copertura del choke-point = sicurezza.** Il rischio #1 è un endpoint che dimentica `_require_project(…, ctx)` → leak cross-tenant. Mitigazione: enumerazione esplicita nel piano + test parametrizzato su tutti gli endpoint protetti + (futuro M5.2) Postgres RLS come rete di sicurezza.
- **Test esistenti:** l'auth cambia il contratto di ogni endpoint (serve sessione). La fixture `auth_client` nel conftest minimizza la riscrittura, ma l'impatto è ampio e va messo in conto nel piano.
- **provider_keys PK change:** la migrazione deve ricreare la PK composita; `keys.py`/`settings.py` aggiornano le query con `org_id`.
- **No JWT:** sessioni server-side → logout/revoca semplici e niente token in JS; costo: una query sessione per richiesta (indicizzata, trascurabile).
- **Continuità interna:** la migrazione preserva i progetti 1/9 e la chiave OpenRouter sotto "Internal" → il team continua a lavorare senza perdere dati.

## 13. Riuso esistente

- `_require_project` (`app/api/analytics.py`) → choke-point reso tenant-aware (riuso del punto già pervasivo).
- `crypto.py`/Fernet (già per le chiavi LLM) → pattern per la gestione segreti; `provider_keys`/`keys.py` estesi con `org_id`.
- Alembic (7 migrazioni esistenti) → nuova migrazione additiva + backfill.
- `conftest.py` (`client`/`db_engine`) → esteso con fixture `org`/`user`/`auth_client`.
- `App.tsx` (orchestratore) + `AppShell`/`Sidebar`/`SettingsPanel` → punto di gating + scheda Membri.
- shadcn/ui (form/input/button) → schermate auth.

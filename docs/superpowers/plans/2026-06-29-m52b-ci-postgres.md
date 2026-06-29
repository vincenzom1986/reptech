# M5.2b — CI + smoke Postgres — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Una CI GitHub Actions che gira l'intera suite anche su Postgres (oltre a frontend), così i bug Postgres-only (che SQLite non vede) vengono catturati ad ogni push/PR.

**Architecture:** `conftest.db_engine` parametrizzato via `TEST_DATABASE_URL` (default SQLite, Postgres in CI); workflow `ci.yml` con job backend (Postgres-service → intera suite su PG + `alembic upgrade head` reale) e job frontend (vitest+build). Verifica pre-merge locale su un Postgres throwaway (mai il DB reale).

**Tech Stack:** GitHub Actions, pytest, SQLAlchemy/psycopg, Alembic, Vite/vitest.

## Global Constraints
- Niente segreti committati (le credenziali Postgres in CI sono quelle effimere del service nel YAML).
- Default senza `TEST_DATABASE_URL` = SQLite in-memory → **locale invariato**, suite veloce.
- `create_all`/`drop_all` è DISTRUTTIVO → in CI agisce solo sul Postgres-service effimero; la verifica locale usa un container Postgres **throwaway** (porta 5544), **MAI** `researchinsight-db-1` (DB reale coi 57k).
- Backend `cd backend && .venv/bin/python -m pytest` (~314 verde su SQLite); deve essere verde anche su Postgres.
- Trailer ESATTO: `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

## File Structure
- `backend/tests/conftest.py` — `db_engine` parametrizzato.
- `.github/workflows/ci.yml` (NUOVO) — job backend (Postgres) + job frontend.

---

### Task 1: Conftest parametrizzato + intera suite verde su Postgres

**Files:**
- Modify: `backend/tests/conftest.py` (solo il fixture `db_engine`)
- Test: la suite esistente, eseguita su un Postgres throwaway (è il gate)

**Interfaces:**
- Produces: `db_engine` che usa Postgres se `TEST_DATABASE_URL` è impostata, altrimenti SQLite (default).

- [ ] **Step 1: Parametrizza `db_engine`** — in `backend/tests/conftest.py` sostituisci il fixture:
```python
@pytest.fixture
def db_engine():
    import os
    url = os.environ.get("TEST_DATABASE_URL")
    if url:
        engine = create_engine(url)  # Postgres in CI: niente arg SQLite-specifici
    else:
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
    Base.metadata.create_all(engine)
    yield engine
    Base.metadata.drop_all(engine)
```
(import `os` in cima al file se non già presente.)

- [ ] **Step 2: SQLite invariato** — `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest -q` (senza env) → deve restare verde (~314), comportamento locale identico.

- [ ] **Step 3: Avvia un Postgres throwaway** (NON il DB reale):
```bash
docker rm -f ri-citest-db 2>/dev/null
docker run -d --name ri-citest-db -e POSTGRES_USER=postgres -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=ri_citest -p 5544:5432 postgres:16
for i in $(seq 1 30); do docker exec ri-citest-db pg_isready -U postgres -d ri_citest >/dev/null 2>&1 && break; sleep 1; done
```

- [ ] **Step 4: Intera suite su Postgres** (il GATE):
```bash
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend
TEST_DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5544/ri_citest .venv/bin/python -m pytest -q
```
Atteso: VERDE, stesso conteggio della suite SQLite (~314). **Se emergono fallimenti → sono bug Postgres-only**: fixali nel codice applicativo (es. GROUP BY su espressioni, ln(0), letterali booleani, sintassi raw SQL non portabile) finché la suite è verde su Postgres. Documenta nel report ogni bug trovato+fixato. Ri-esegui Step 2 (SQLite) per confermare che i fix non rompano SQLite.

- [ ] **Step 5: Teardown throwaway** — `docker rm -f ri-citest-db`.

- [ ] **Step 6: Commit**
```bash
git add backend/tests/conftest.py  # + eventuali file applicativi fixati allo Step 4
git commit -m "test(ci): conftest db_engine parametrizzato via TEST_DATABASE_URL (suite anche su Postgres)"
```

---

### Task 2: Workflow GitHub Actions

**Files:**
- Create: `.github/workflows/ci.yml`

**Interfaces:**
- Consumes: `db_engine` parametrizzato (Task 1); `backend/requirements.txt`; `frontend/package-lock.json`; alembic legge `settings.database_url` (= env `DATABASE_URL`).

- [ ] **Step 1: Crea `.github/workflows/ci.yml`**:
```yaml
name: CI
on:
  push:
    branches: [main]
  pull_request:

jobs:
  backend:
    runs-on: ubuntu-latest
    services:
      postgres:
        image: postgres:16
        env:
          POSTGRES_USER: postgres
          POSTGRES_PASSWORD: postgres
          POSTGRES_DB: research_insight_test
        ports:
          - 5432:5432
        options: >-
          --health-cmd "pg_isready -U postgres"
          --health-interval 5s --health-timeout 5s --health-retries 10
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.13"
      - name: Install backend deps
        working-directory: backend
        run: pip install -r requirements.txt
      - name: Pytest on Postgres
        working-directory: backend
        env:
          TEST_DATABASE_URL: postgresql+psycopg://postgres:postgres@localhost:5432/research_insight_test
        run: python -m pytest -q
      - name: Alembic upgrade head on fresh Postgres
        working-directory: backend
        env:
          PGPASSWORD: postgres
          DATABASE_URL: postgresql+psycopg://postgres:postgres@localhost:5432/research_insight_mig
        run: |
          psql -h localhost -U postgres -c "CREATE DATABASE research_insight_mig;"
          python -m alembic upgrade head

  frontend:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version: "20"
      - name: Install frontend deps
        working-directory: frontend
        run: npm ci
      - name: Vitest
        working-directory: frontend
        run: npx vitest run
      - name: Build
        working-directory: frontend
        run: npm run build
```

- [ ] **Step 2: Valida lo YAML** (sintassi, in locale):
```bash
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight
.venv-any-python -c 'import yaml,sys; yaml.safe_load(open(".github/workflows/ci.yml")); print("yaml ok")'
# se non c'è pyyaml a mano:
backend/.venv/bin/python -c 'import yaml; yaml.safe_load(open(".github/workflows/ci.yml")); print("yaml ok")'
```
Atteso: `yaml ok`. (pyyaml è una dep transitiva comune; se manca, `python -c "import json"` non basta per YAML — usa il venv backend che ha pyyaml via le dep, oppure salta validando a vista la struttura.)

- [ ] **Step 3: Coerenza coi comandi reali** — verifica a vista che i comandi del workflow combacino con quelli che funzionano in locale: `pip install -r requirements.txt` (cwd backend), `python -m pytest -q` con `TEST_DATABASE_URL`, `alembic upgrade head` con `DATABASE_URL`, `npm ci`/`npx vitest run`/`npm run build` (cwd frontend). `psql` è preinstallato sui runner ubuntu-latest.

- [ ] **Step 4: Commit**
```bash
git add .github/workflows/ci.yml
git commit -m "ci: GitHub Actions (suite su Postgres + alembic upgrade + frontend vitest/build)"
```

> NB: il workflow viene ESEGUITO da GitHub solo DOPO che è su `main` (post-merge). La sua correttezza pre-merge è data da: (a) YAML valido (Step 2), (b) l'intera suite verde su Postgres throwaway (Task 1 Step 4) che prova gli stessi comandi/ambiente. La prima run reale si osserva su GitHub dopo il push.

---

## Self-Review (compilata)
**Spec coverage:** §1 conftest parametrizzato → Task 1; §2 workflow (job backend Postgres+migrazione, job frontend) → Task 2; §3 verifica pre-merge su Postgres throwaway → Task 1 step 3-5; sicurezza (mai DB reale, throwaway 5544) → Global + Task 1. Rimandati (branch-protection, coverage, caching) NON in alcun task ✓.

**Placeholder scan:** codice completo per conftest e per ci.yml (YAML intero). Lo Step 4 di Task 1 ("se emergono fallimenti, fixa i bug Postgres-only") NON è un placeholder: è il cuore del valore (scoprire/fixare i bug Postgres-only) — non possiamo predire QUALI bug senza eseguire, ma il comando e il criterio (suite verde su PG) sono espliciti, e ogni fix va documentato nel report.

**Type consistency:** `TEST_DATABASE_URL` (conftest ↔ workflow) coerente; `DATABASE_URL` per alembic (= settings.database_url, confermato env.py:11); porte: throwaway locale 5544 (≠ reale 5432/5433/5434), CI service 5432 (isolato nel runner).

**Rischio #1 (dati reali):** Task 1 step 3/4 usano ESCLUSIVAMENTE il container throwaway `ri-citest-db` su 5544; il DB reale `researchinsight-db-1` non è mai toccato. Esplicito in più punti.
**Rischio #2 (bug Postgres-only emergenti):** se la suite NON è verde su Postgres, è atteso che ci siano fix applicativi (è lo scopo); Task 1 li include nel suo scope + ri-verifica SQLite. Se i fix fossero molti/grossi, l'implementer segnala DONE_WITH_CONCERNS.
**Rischio #3 (npm ci):** richiede package-lock.json → presente (confermato). Python 3.13 in CI: se una wheel non risolve, bumpare la versione (impl detail, non blocca il design).

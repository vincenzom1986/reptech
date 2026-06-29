# M5.2b — CI + smoke Postgres — Design

**Data:** 2026-06-29
**Branch:** `m52b-ci-postgres` (off `main` @ b07cfeb)
**Parte di:** M5.2 ops-hardening (a) config/secrets ✅, **b) CI+smoke Postgres** [questo], c) observability.

## Goal
Una pipeline GitHub Actions che, ad ogni push su `main` e ad ogni PR, esegua i test e — soprattutto — catturi i **bug Postgres-only** che SQLite (usato dai test in-memory) non vede. Lezione ricorrente: 3+ bug (GROUP BY su espressioni, `ln(0)`, letterali booleani `0/1` vs `false/true`) sono sfuggiti ai test SQLite e colti solo dallo smoke manuale su Postgres.

## Contesto
- **Nessuna CI** oggi (no `.github/workflows`).
- `backend/tests/conftest.py` `db_engine`: hardwired `create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)` + `Base.metadata.create_all/drop_all`. Args SQLite-specifici.
- `backend/requirements.txt`: include `psycopg[binary]>=3.2`, `alembic>=1.13`, `pytest>=8.0` (driver Postgres disponibile in CI).
- Frontend `package.json` scripts: `test` = `vitest run`, `build` = `tsc -b && vite build`. Nessun `engines`.
- Venv locale: Python 3.14.4 (molto recente).
- Repo: GitHub privato `vincenzom1986/research-insight`. Flusso utente: ff diretto su `main` (no PR abituali). DB reale locale `researchinsight-db-1` coi 57k → MAI usarlo per i test (create_all/drop_all è distruttivo).

## Decisioni (brainstorming)
1. **Intera suite anche su Postgres** in CI (non solo uno smoke): `db_engine` parametrizzato via `TEST_DATABASE_URL`.
2. **+ `alembic upgrade head`** su un Postgres fresco (catena di migrazioni DDL reale).
3. Job **frontend** (vitest + build). Trigger `push` su main + `pull_request`. Runner Python **3.13**, Node **20**. Branch-protection fuori scope.

## Approccio
Conftest parametrizzato (default SQLite per il locale, Postgres se `TEST_DATABASE_URL`); workflow con un Postgres-service effimero; la copertura Postgres-only viene da (a) intera suite su PG e (b) migrazione reale su PG.

---

## Componenti

### 1. Conftest parametrizzato (`backend/tests/conftest.py`)
Modificare SOLO il fixture `db_engine`:
```python
import os
@pytest.fixture
def db_engine():
    url = os.environ.get("TEST_DATABASE_URL")
    if url:
        engine = create_engine(url)            # Postgres in CI; niente arg SQLite
    else:
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    yield engine
    Base.metadata.drop_all(engine)
```
Default (nessun env) = SQLite in-memory come oggi → **locale invariato, suite veloce**. Con `TEST_DATABASE_URL` → l'intera suite gira su Postgres.
> NB: gli altri fixture (`db_org_id`, `client`, ecc.) usano `db_engine` → ereditano automaticamente Postgres quando l'env è impostato. Verificare che nessun test usi sintassi SQLite-only nelle query raw (i test usano l'ORM/`text()` standard → ok; se emerge un caso, è esattamente il bug Postgres-only che vogliamo scoprire).

### 2. Workflow CI (`.github/workflows/ci.yml`, nuovo)
- `on: { push: { branches: [main] }, pull_request: {} }`.
- **Job `backend`** (runs-on ubuntu-latest):
  - `services.postgres`: image `postgres:16`, env `POSTGRES_USER/PASSWORD/DB` (effimeri, es. postgres/postgres/research_insight_test), `ports: 5432:5432`, healthcheck `pg_isready`.
  - `actions/setup-python@v5` con `python-version: "3.13"`.
  - `pip install -r backend/requirements.txt`.
  - **Step suite-Postgres**: `working-directory: backend`, env `TEST_DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/research_insight_test`, run `python -m pytest -q` → intera suite su Postgres.
  - **Step migrazione reale**: crea un DB fresco (es. `research_insight_mig` via `psql`/`createdb` o un secondo DB nel service), env `DATABASE_URL=...mig`, run `python -m alembic upgrade head` → la catena Alembic deve applicarsi pulita su Postgres (exit 0). (In alternativa girare l'upgrade sullo stesso DB test PRIMA della suite o su un DB dedicato; l'importante è esercitare il DDL reale su Postgres.)
- **Job `frontend`** (runs-on ubuntu-latest): `actions/setup-node@v4` `node-version: 20`, `working-directory: frontend`, `npm ci`, `npx vitest run`, `npm run build`.
- Nessun segreto: le credenziali Postgres sono quelle effimere del service nel YAML (non segreti reali).

### 3. Verifica pre-merge (locale, NON sul DB reale)
Prima del merge, validare la parametrizzazione + che l'intera suite passi DAVVERO su Postgres, usando un Postgres **throwaway** isolato (NON `researchinsight-db-1`):
```bash
docker run -d --name ri-citest-db -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=ri_citest -p 5544:5432 postgres:16
# attendi healthy, poi:
cd backend && TEST_DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5544/ri_citest .venv/bin/python -m pytest -q
docker rm -f ri-citest-db
```
Deve risultare verde (stesso conteggio della suite SQLite, ~314). Se emergono fallimenti, sono bug Postgres-only da fixare (parte del valore di M5.2b). NB: porta 5544 per non collidere con 5432/5433.

---

## Data flow (CI)
push/PR → GitHub Actions → job `backend` (Postgres-service up → install → pytest su `TEST_DATABASE_URL` Postgres → alembic upgrade head su DB fresco) ∥ job `frontend` (vitest + build). Verde = nessun bug Postgres-only/regressione.

## Error handling / safety
- **Distruttività**: `db_engine` fa `drop_all` → in CI agisce solo sul DB effimero del service; in locale la verifica usa un container throwaway dedicato — **MAI il DB reale**.
- Default senza `TEST_DATABASE_URL` = SQLite → locale e abitudini invariate.
- Se una wheel non risolve su Python 3.13 in CI, bumpare la `python-version` (es. 3.12 o 3.14) finché l'install passa (impl detail).
- Postgres service non healthy → il job fallisce all'avvio (healthcheck) — comportamento corretto.

## Testing
- La verifica pre-merge (componente 3) È il test: l'intera suite deve passare su un Postgres reale (throwaway) — prova sia la parametrizzazione conftest sia l'assenza di bug Postgres-only correnti.
- Il workflow stesso si valida al primo push su `main` post-merge (la run GitHub Actions deve diventare verde). NB: il workflow gira solo dopo che il file è su GitHub.
- Frontend invariato (vitest+build già verdi).

## Scope
**In:** conftest parametrizzato; `.github/workflows/ci.yml` (job backend con Postgres-service: intera suite su PG + alembic upgrade reale; job frontend); verifica pre-merge su Postgres throwaway.
**Rimandato:** branch-protection / required status checks (l'utente fa ff diretto su main); coverage report/badge; caching avanzato (pip/npm cache) come ottimizzazione; matrix multi-versione.

## Open questions
Nessuna (strategia test, trigger, versioni, branch-protection risolti in brainstorming).

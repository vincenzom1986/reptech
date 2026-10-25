# Separazione RepTech — Tempo 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** RepTech vive in un repo GitHub privato suo (`vincenzom1986/reptech`), in una cartella sua, con container, volume dati e porte propri; Research.Insight resta identico.

**Architecture:** Clone locale del repo con storia fino a `fe825e0` (merge PR #3), scollegato da research-insight; un solo commit "standalone" che cambia nome progetto Compose, porte, marchio di default e documentazione; stack Docker separato con DB nuovo; verifica completa; solo alla fine creazione del repo GitHub e push.

**Tech Stack:** git, gh CLI, Docker Compose v5, FastAPI/Alembic/Postgres 16, React/Vite/vitest, pytest.

**Spec:** `docs/superpowers/specs/2026-10-23-separazione-reptech-design.md` (nel repo Research.Insight)

## Global Constraints

- Cartella di lavoro: `/Users/vincenzoalbertomarrari/AppAI/RepTech`. **Nessun comando che scrive** dentro `/Users/vincenzoalbertomarrari/AppAI/Research.Insight`.
- Commit di partenza: `fe825e0054fef5e4f4f9ab7f16efb00eaf99bb750`.
- Porte RepTech: db `5434:5432`, backend `8003:8000`, frontend `5300:80`. Nome progetto Compose: `reptech`.
- Marchio di default: `BRAND_NAME=RepTech`.
- Nomi interni (DB `research_insight`, pacchetti, moduli) **invariati**.
- Mai scrivere password/token nei file tracciati o in riga di comando; credenziali admin solo in `RepTech/.env` (gitignorato), scritto dall'utente; **non leggerne né stamparne il contenuto**.
- Nessun push su `research-insight`. Unica azione esterna: `gh repo create` + push di `main` (Task 5).
- Nessuna cancellazione di dati; mai `docker compose down -v` sui progetti `researchinsight`.
- Commit con trailer `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- `$SCRATCH` = `/private/tmp/claude-501/-Users-vincenzoalbertomarrari-AppAI-Research-Insight/a16773a2-8fbf-4ba2-9acf-30e40324ebe8/scratchpad` (file di lavoro temporanei).
- `ADMIN_EMAIL`/`ADMIN_PASSWORD` diventano obbligatori per `docker compose up` (`${VAR:?…}`): servono solo al primo avvio per creare l'owner, ma tenerli obbligatori impedisce di partire per sbaglio con un DB senza utenti. Scelta accettata.

## Review Focus

1. **Volume condiviso per sbaglio** — se il progetto Compose non si chiamasse `reptech`, RepTech userebbe il volume `researchinsight_pgdata`; atteso: volume `reptech_pgdata` distinto (controllo in Task 2 e Task 4).
2. **Push nel repo sbagliato** — atteso: `git remote -v` vuoto fino al Task 5, poi solo `reptech` (controlli in Task 1 e Task 5).
3. **DB vuoto senza admin** — se `.env` manca, nessun utente può entrare; atteso: l'avvio si ferma prima con un messaggio chiaro (controllo in Task 3).
4. **Catena migrazioni da zero** — atteso: `alembic upgrade head` su DB vergine arriva a `z6d7e8f9a0b1` senza errori (Task 3 e Task 4).
5. **Research.Insight toccato** — atteso: stessi container/porte/stato git di prima (snapshot in Task 1, confronto in Task 4).

---

### Task 1: Copia locale scollegata

**Files:** nessun file modificato; crea la cartella `/Users/vincenzoalbertomarrari/AppAI/RepTech`.

**Interfaces:**
- Produces: repo git in `~/AppAI/RepTech` con solo `main` su `fe825e0`, nessun remote; file `scratchpad/ri-before.txt` (snapshot di Research.Insight).

- [ ] **Step 1: Snapshot di Research.Insight (per il confronto finale)**

Run:
```bash
{ git -C /Users/vincenzoalbertomarrari/AppAI/Research.Insight rev-parse HEAD; git -C /Users/vincenzoalbertomarrari/AppAI/Research.Insight status --porcelain; docker ps --format '{{.Names}} {{.Ports}}' | sort; curl -s -o /dev/null -w '%{http_code}\n' localhost:8002/ready; curl -s -o /dev/null -w '%{http_code}\n' localhost:5200/; } > "$SCRATCH/ri-before.txt"
```
Expected: file con hash, porte `5200/8002/5432`, due `200`.

- [ ] **Step 2: Clone e riposizionamento**

Run:
```bash
git clone --no-local /Users/vincenzoalbertomarrari/AppAI/Research.Insight /Users/vincenzoalbertomarrari/AppAI/RepTech
cd /Users/vincenzoalbertomarrari/AppAI/RepTech && git checkout -B main fe825e0054fef5e4f4f9ab7f16efb00eaf99bb750 && git remote remove origin
git for-each-ref --format='%(refname:short)' refs/heads | grep -vx main | xargs -r git branch -D
git gc --prune=now -q
```

- [ ] **Step 3: Verifica**

Run: `git log -1 --format=%H; git branch; git remote -v; git status --porcelain`
Expected: `fe825e0054fe…`, solo `* main`, nessun remote, working tree pulito; `git log --oneline | grep -i brandwatch` vuoto.

---

### Task 2: Commit "RepTech standalone"

**Files:**
- Modify: `docker-compose.yml` (riga 1 `name: reptech`; porte `5434:5432`, `8003:8000`, `5300:80`; `BRAND_NAME: ${BRAND_NAME:-RepTech}`; `BRAND_TAGLINE: ${BRAND_TAGLINE:-reputazione e tutela della clientela}`; passthrough `ADMIN_EMAIL: ${ADMIN_EMAIL:?…}` e `ADMIN_PASSWORD: ${ADMIN_PASSWORD:?…}` nel servizio backend)
- Modify: `docker-compose.verify.yml` (porte `5435:5432`, `8004:8000`: non collidere con il verify di Research.Insight 5433/8001)
- Modify: `ml/reptech_ml/demo_seed.py:98` (default `--url` → `http://localhost:8003`)
- Modify: `.env.example` (aggiunge `ADMIN_EMAIL=` e `ADMIN_PASSWORD=` vuoti con commento "solo primo avvio")
- Modify: `CLAUDE.md`, `AGENTS.md`, `README.md`, `ml/README.md`, `docs/reptech/demo.md` (porte/URL)

**Interfaces:**
- Produces: `docker compose config` del progetto `reptech` usato da Task 3–4.

- [ ] **Step 1: Modificare `docker-compose.yml` e `docker-compose.verify.yml` come sopra**

`${VAR:?messaggio}` fa fallire Compose con un messaggio leggibile se manca la variabile (Review Focus 3). Messaggio: `"manca ADMIN_EMAIL in .env (vedi .env.example)"` e analogo per la password.

- [ ] **Step 2: Verifica della configurazione risultante**

Run (con variabili finte solo in questo comando, mai salvate):
```bash
ADMIN_EMAIL=x@example.test ADMIN_PASSWORD=placeholder docker compose config --format json | python3 -c "import json,sys;c=json.load(sys.stdin);print(c['name']);[print(s,[p['published'] for p in v.get('ports',[])]) for s,v in c['services'].items()];print(list(c['volumes']))"
docker compose config 2>&1 | head -2
```
Expected: `reptech`; `db ['5434']`, `backend ['8003']`, `frontend ['5300']`; volumi `pgdata`, `hfmodels` (diventano `reptech_pgdata`, `reptech_hfmodels`); il secondo comando, senza variabili, stampa `manca ADMIN_EMAIL in .env`.

- [ ] **Step 3: Documentazione**

`CLAUDE.md` e `AGENTS.md`: in testa una sezione "Progetto separato" (repo `vincenzom1986/reptech`, separato da Research.Insight il 2026-10-23 dal commit `fe825e0`, nessuna sincronizzazione; porte 5300/8003/5434; avvio `docker compose up -d --build`; demo `python -m reptech_ml.demo_seed --reset`). `README.md`: titolo e introduzione RepTech, sezione avvio con le nuove porte e il file `.env`. `ml/README.md`, `docs/reptech/demo.md`: sostituire `:8002`/`:5200` con `:8003`/`:5300`.

Verifica: `grep -rnE "localhost:(8002|5200)|\"5432:5432\"|\"8000:8000\"|\"5200:80\"" -- *.md ml docs/reptech docker-compose*.yml` → nessun risultato. (`tests/test_reptech_demo_seed.py` usa il client di test, non la porta: lo esercita la suite del Task 3.)

- [ ] **Step 4: Commit**

```bash
git add docker-compose.yml docker-compose.verify.yml .env.example ml/reptech_ml/demo_seed.py CLAUDE.md AGENTS.md README.md ml/README.md docs/reptech/demo.md
git commit -m "chore: RepTech standalone (own compose project, ports 5300/8003/5434, brand)"
```

---

### Task 3: Suite di test nel nuovo repo

**Files:** nessuno tracciato (crea `backend/.venv`, `frontend/node_modules`, gitignorati).

- [ ] **Step 1: Ambiente backend**

Run: `cd backend && python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt pytest`
Expected: termina senza errori.

- [ ] **Step 2: Suite backend SQLite**

Run: `.venv/bin/python -m pytest -q -x`
Expected: tutti PASS (~860 test, numero dal ledger ondata 8 + conservazione).

- [ ] **Step 3: Suite backend su Postgres usa-e-getta + catena migrazioni da zero**

Run:
```bash
docker run -d --rm --name reptech-citest-db -e POSTGRES_PASSWORD=pg -p 5545:5432 postgres:16
# attendere pg_isready, poi creare i DB citest e mig
TEST_DATABASE_URL=postgresql+psycopg://postgres:pg@127.0.0.1:5545/citest .venv/bin/python -m pytest -q
DATABASE_URL=postgresql+psycopg://postgres:pg@127.0.0.1:5545/mig .venv/bin/alembic upgrade head && DATABASE_URL=postgresql+psycopg://postgres:pg@127.0.0.1:5545/mig .venv/bin/alembic current
docker stop reptech-citest-db
```
Expected: suite PASS; `alembic current` = `z6d7e8f9a0b1 (head)`. Mai usare la porta 5432 o 5434.

- [ ] **Step 4: ml + frontend**

Run: installare le dipendenze esattamente come il job `ml` di `.github/workflows/ci.yml`, poi `cd ../ml && ../backend/.venv/bin/python -m pytest -q` (i test BERTopic/sklearn/gensim si saltano da soli se mancano le dipendenze opzionali) · `cd ../frontend && npm ci && npx vitest run && npm run build`
Expected: tutti PASS, build senza errori.

---

### Task 4: Stack RepTech acceso e verificato

**Interfaces:**
- Consumes: `.env` scritto dall'utente con `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `REPTECH_DEMO_EMAIL` (= admin), `REPTECH_DEMO_PASSWORD` (= admin). **Bloccante: chiedere all'utente di crearlo; non leggerlo.**

- [ ] **Step 1: Porte libere**

Run: `for p in 5300 8003 5434; do lsof -iTCP:$p -sTCP:LISTEN -n -P >/dev/null && echo "$p OCCUPATA"; done`
Expected: nessuna riga.

- [ ] **Step 2: Avvio**

Run: `docker compose up -d --build` (in background, può superare 2 minuti), poi `curl -s localhost:8003/ready`
Expected: `{"status":"ready"}`; `docker volume ls | grep reptech_pgdata` presente; `docker compose exec db psql -U postgres -d research_insight -Atc "select version_num from alembic_version"` = `z6d7e8f9a0b1`.

- [ ] **Step 3: Demo**

Run: `cd ml && set -a && . ../.env && set +a && ../backend/.venv/bin/python -m reptech_ml.demo_seed --url http://localhost:8003 --reset`
Expected: progetto demo creato (~2.400 righe), arricchimento completato.

- [ ] **Step 4: Prova nel browser** (built-in browser)

`http://localhost:5300` → login → marchio "RepTech" → progetto demo → Home, Social, News, Report (scarica un PDF) senza errori in console.

- [ ] **Step 5: Research.Insight intatto**

Rigenerare lo snapshot del Task 1 Step 1 in `$SCRATCH/ri-after.txt` e confrontare con le sole righe `researchinsight-*`: `diff <(grep -v reptech "$SCRATCH/ri-before.txt") <(grep -v reptech "$SCRATCH/ri-after.txt")` → nessuna differenza.

---

### Task 5: Repo GitHub e CI

- [ ] **Step 1: Creazione e push** (unica azione esterna, già approvata con la spec)

Run: `gh repo create vincenzom1986/reptech --private --description "RepTech — reputazione e tutela della clientela (separato da Research.Insight)" --source . --remote origin --push`
Expected: URL del repo; `git remote -v` mostra solo `origin → …/reptech.git`.

- [ ] **Step 2: Controllo CI (una volta, non in loop)**

Run: `gh run list -R vincenzom1986/reptech --limit 3`
Expected: run `CI` partita sul push; esito da riportare all'utente quando termina. `e2e-daily` non parte al push (solo cron) e si salta finché mancano i secrets.

- [ ] **Step 3: Consegna**

Riepilogo all'utente: URL repo, porte, come avviare, i 4 secrets `E2E_*` da reinserire in GitHub → Settings → Secrets se vuole il test giornaliero, e che il Tempo 2 attende un nuovo via.

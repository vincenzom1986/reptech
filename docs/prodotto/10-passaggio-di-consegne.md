# Passaggio di Consegne — Research.Insight

**Data:** 2026-10-24
**Stato del codice:** `main` @ `f148cdf`, allineato con GitHub (`vincenzom1986/research-insight`), albero di lavoro pulito
**Database locale:** testa migrazioni `ff6a7b8c9d0e`
**Test:** 948 backend su SQLite · 946 su Postgres · 150 frontend, tutti verdi

Questo documento serve a chi prende in mano il progetto senza averne seguito la storia. Dice cos'è, come si avvia, cosa è stato fatto di recente, cosa resta aperto e le trappole note. I dettagli tecnici stanno nei documenti collegati: non vengono ripetuti qui.

---

## 1. Cos'è, in una pagina

Research.Insight è una web app di **social listening e analisi reputazionale**. Importa export di Brandwatch, Sprinklr e Apify (o scarica le mention dalle API Brandwatch), li porta in un unico schema, calcola indici di Visibilità e Impatto Reputazionale, genera temi e sintesi con un modello AI e produce report CSV, XLSX, PPTX. Ha un modulo separato, **RepTech**, per enti regolatori (gara Banca d'Italia G001/26).

| Livello | Tecnologia |
|---|---|
| Backend | Python, FastAPI, SQLAlchemy 2.0, Alembic, Polars, LiteLLM |
| Frontend | React, TypeScript, Vite, Tailwind, shadcn/ui, Recharts |
| Database | PostgreSQL 16 (SQLite in memoria nei test) |
| Esecuzione | Docker Compose (db, backend, frontend con Nginx) |

Documenti di riferimento, nell'ordine in cui leggerli:

1. [01-PRD.md](01-PRD.md) — cosa fa e per chi
2. [03-SRS.md](03-SRS.md) — architettura, moduli, tabelle, API (+ `architettura.excalidraw`)
3. [04-requisiti-funzionali.md](04-requisiti-funzionali.md) e [05-requisiti-non-funzionali.md](05-requisiti-non-funzionali.md)
4. [06](06-audit-funzionale.md), [07](07-audit-cosa-togliere.md), [08](08-audit-ux.md) — audit del 23/10 con sezione "Stato" in fondo
5. [09-percorso-di-realizzazione.md](09-percorso-di-realizzazione.md) — tre strade possibili e raccomandazione
6. `CLAUDE.md` nella radice — il diario tecnico completo, ondata per ondata (lungo, ma è la fonte di verità)

## 2. Come si avvia in locale

Serve Docker Desktop con **almeno 6 GB di RAM** assegnati (vedi §5, trappola n.1).

```bash
docker compose -f docker-compose.yml -f docker-compose.local8002.yml up -d --build
```

- Interfaccia: http://localhost:5200
- Backend: http://localhost:8002 (`/ready` risponde 200 quando il database è raggiungibile)
- Database: porta 5432, database `research_insight`

`docker-compose.local8002.yml` **non è su GitHub** (contiene email e password dell'utente amministratore iniziale, `ADMIN_EMAIL`/`ADMIN_PASSWORD`). Chi clona il repo deve ricrearlo partendo da `docker-compose.yml` e `.env.example`. Mai mettere chiavi o password in file versionati.

Le migrazioni del database partono da sole all'avvio del backend. Dopo una modifica al frontend va ricostruito il container: `… up -d --build frontend`.

## 3. Come si lavora

**Test backend** (dalla cartella `backend/`, con il virtualenv `.venv`):

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/pytest -o addopts="" -q
```

**Test anche su Postgres** (obbligatorio prima di un merge che tocca query SQL: SQLite è permissivo su GROUP BY e sui booleani e lascia passare errori che Postgres rifiuta):

```bash
docker run -d --rm --name ri-citest-db -e POSTGRES_PASSWORD=pg -e POSTGRES_DB=citest -p 5544:5432 postgres:16
TEST_DATABASE_URL=postgresql+psycopg://postgres:pg@127.0.0.1:5544/citest .venv/bin/pytest -o addopts="" -q
docker stop ri-citest-db
```

Mai lanciare i test contro il database reale sulla porta 5432: i test creano e distruggono le tabelle.

**Frontend** (da `frontend/`): `npx vitest run`, `npx tsc -b`, `npm run build`.

**CI:** GitHub Actions esegue la suite su Postgres reale e la build del frontend a ogni push e pull request.

**Regole di progetto che non si negoziano:**
- Ogni funzione analitica ha una versione Python "pura" e una SQL che devono dare lo stesso risultato: ogni modifica porta un test di parità.
- Nessuna chiamata reale ai modelli AI nei test: esistono generatori "Fake" per ogni funzione.
- Le migrazioni sono additive, con id univoci (nel 2026-10 due migrazioni con lo stesso id hanno fatto saltare una colonna: vedi §5).
- Ogni nuova tabella con chiave esterna verso `projects` o `mentions` va aggiunta a `delete_project_cascade`.
- I segreti stanno solo in variabili d'ambiente e `.env`.

## 4. Cosa è stato fatto di recente (23-24 ottobre 2026)

Sessione di audit completo e correzioni, 20 commit. In ordine di importanza per chi eredita il progetto:

| Area | Cosa è cambiato | Perché conta |
|---|---|---|
| Connettore API Brandwatch | Legge reach, follower e interazioni dai campi per piattaforma (prima leggeva solo `impressions` e `twitterFollowers`); i dati già importati sono stati ricalcolati | Prima i progetti da API avevano reach e interazioni a zero |
| Filtro brand | Vale anche su Temi e "Chiedi ai dati" (prima la chip era accesa ma non filtrava) | I report per brand erano sbagliati su quelle pagine |
| Indice di Visibilità | Se la reach copre meno del 15% dei post, il suo peso va sugli altri componenti e la card lo dichiara | Negli export reali la reach è quasi sempre vuota |
| Sorgente dei dataset | Riconosciuta dalle intestazioni e salvata (`source_tool`); gli export "ConversationStreamDistribution" sono **Sprinklr**, non Brandwatch | L'export CSV ora riporta la provenienza |
| Classifiche | Esclusi firme di sistema (admin, root, "RSS feed") e domini spam; anche dai post rappresentativi | Le top-5 erano inquinate |
| Temi | Keyword generiche scartate alla generazione (es. "AI" che coincide con la preposizione "ai"), badge "promo" ricalibrato | Un tema copriva l'87% delle mention |
| Prestazioni | "Mostra conversazioni" di un tema da 57 s a < 1 s; VACUUM e autovacuum su `mentions`; indice parziale sulle righe attive; 256 MB di memoria condivisa per Postgres | Il database non si puliva mai da solo |
| Interfaccia | Indici in cima alla Dashboard, numeri formattati in modo uniforme, barra filtri unica e fissa su tutte le pagine, etichette sulle bolle dei temi, sezione Dati con un solo pannello "Arricchisci i dati" | Esito degli audit UX |
| Registro e precalcolo | L'eliminazione di un dataset è nel registro di sicurezza (chi, quale, quante righe, senza testi); i Temi per brand sono precalcolati (prima apertura con brand da 11 s a istantanea) | Prima non c'era traccia di chi toglieva dati |
| Temi senza testi | La pagina Temi non legge più il testo: ogni mention ha una firma (`text_sig`) e il badge "promo" conta le firme distinte; Temi a cache fredda 40-52 s → 5 s | Era la pagina più lenta alla prima apertura |
| Sintesi AI | Rimosso l'"executive summary" separato: la card in Dashboard mostra lo stesso insight del Report e delle slide | Una sola chiamata AI invece di due |
| Dipendenze | `pytest` fuori dall'immagine di produzione; `passlib` sostituito da `bcrypt` diretto (gli hash esistenti restano validi) | Libreria non mantenuta dal 2020 |
| Drill-down degli indici | La data dell'estremo nella card Visibilità/Reputazionale apre il box "Picco" con il post rappresentativo (`GET /analytics/index-peak`) | Chiude la serie "Picchi spiegati" |
| Temi rigenerati | Test01 rigenerato con il nuovo prompt: tema maggiore 87% → 68%, badge promo 10/12 → 1/8 | Prova sul campo che il filtro delle keyword generiche funziona |
| Test | L'utente di test è una riga reale nel database: la suite passa anche su Postgres (prima 7 test fallivano solo lì) | Prima suite completamente verde su entrambi i database |

## 5. Trappole note (leggere prima di toccare qualcosa)

1. **Memoria.** Il Mac ha **8 GB di RAM**: la VM di Docker non può averne 6 (3,6 GB è il massimo realistico). Il backend arriva a 2,9 GB durante la generazione dei temi su 77k mention. Una operazione pesante alla volta, **sempre a precalcolo finito** (`warmer: progetto N completato` nei log), e mai un secondo Postgres con copie grandi: macOS uccide la VM (signal 9). Se Docker non risponde dopo un crash: `pkill -9 -f com.docker.backend`, poi `open -a Docker`; i dati stanno nei volumi e non si perdono.
2. **Il precalcolo (warmer) parte a ogni riavvio** e tiene occupato il backend 6-19 minuti sui progetti da 77k mention. Le prime richieste dopo un riavvio sono lente per questo, non per un bug.
3. **SQLite nei test non è Postgres.** Due classi di errori (GROUP BY rigoroso, booleani `0/1` vs `true/false`) passano su SQLite e falliscono su Postgres. Smoke su Postgres prima del merge.
4. **Migrazioni con lo stesso id.** Se due file di migrazione dichiarano lo stesso `revision`, Alembic ne esegue una sola e il database si crede aggiornato. Controllo: `grep -h "^revision" backend/alembic/versions/*.py | sort | uniq -d` deve essere vuoto.
5. **Backfill in memoria.** Un ricalcolo che carica tutte le righe insieme (con la colonna `raw`, molto pesante) manda il container fuori memoria. Sempre a blocchi (keyset da 1000), come in `backfill_bw_metrics_from_raw`.
6. **Il working tree è condiviso.** I container si costruiscono dai file sul disco: prima di ogni lavoro, `git status`. In passato un'altra sessione ha fatto commit e deploy in parallelo.
7. **Dati reali incompleti.** Negli export reach/engagement/views sono a 0%; usare interazioni e follower come proxy. I pannelli Geo/Genere/Età si nascondono sotto il 15% di copertura.
8. **Casino/bet non sono spam per tutti.** Le regole anti-rumore escludono i domini con termini tipici dello spam ma non "casino"/"bet": per l'Agenzia Dogane e Monopoli sono stampa legittima. Dipende dal cliente.
9. **`docker-compose.local8002.yml` è gitignorato** per le credenziali. Non committarlo mai.

## 6. Cosa resta aperto

**Immediato (chi eredita può farlo in un'ora):**
- Installare i plugin QA My App e Axe Accessibility (catalogo Anthropic) ed eseguire `/qa-my-app:init` e `run-all`.

**Decisioni di prodotto mai prese:**
- **M5.3 Billing**: l'unica cosa che blocca la vendita esterna.
- **Sezione "Fonti"**: quali connettori offrire e con quale profilo legale. Advisory già dato: niente scraping proprietario dei social (ToS/GDPR); oggi ci sono export, API Brandwatch, RSS e GDELT.

**Debito noto, non urgente:** il precalcolo di 6-19 minuti su 77k è CPU su testo (la leva vera sarebbe la ricerca full-text dentro Postgres); export XLSX su 77k ~5 minuti; la pagina Temi alla prima visita ~40 s.

**Ricerca testuale in Postgres (spike concluso, nulla cablato):** vedi `docs/superpowers/specs/2026-10-25-textsearch-postgres-spike.md`. La word cloud via `tsvector` passa (100% di sovrapposizione) ma farebbe risparmiare solo ~2 minuti su 6-19 di precalcolo e costa una riscrittura della tabella (~100 s di lock): da decidere. Il match di temi e brand in SQL NON è equivalente (URL, sigle, punteggiatura): resta in Python.

## 7. Ambiente locale di riferimento

- App: http://localhost:5200 → backend :8002 → DB :5432
- Progetti sul database locale: 50 "Test01" (77k mention, brand ADM, dati giugno 2025–luglio 2026), 91 "Brandwatch" (52k, dalle API, set–ott 2026), 88 "Finale", 84-87 progetti di prova Apify/JSON
- Modelli AI: chiavi per organizzazione, gestite in Impostazioni; l'organizzazione "Internal" usa OpenRouter

## 8. Chi contattare / dove chiedere

- Proprietario del progetto: Vincenzo Alberto Marrari (EY)
- Repository: GitHub `vincenzom1986/research-insight`, branch `main`
- Storia tecnica dettagliata: `CLAUDE.md` (gemello: `AGENTS.md`), un bullet per ogni ondata, con misure e decisioni
- Specifiche e piani delle ondate: `docs/superpowers/specs/` e `docs/superpowers/plans/`

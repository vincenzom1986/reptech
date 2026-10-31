# RepTech

**Indicatori di reputazione di tutela degli intermediari vigilati, a partire da ciò che clienti e cittadini scrivono sui social e da ciò che pubblica la stampa.**

RepTech è il prototipo costruito per la procedura Banca d'Italia **24I11 – G001/26** ("soluzione IT in modalità SaaS per la produzione di indicatori di reputazione di tutela degli intermediari"). Legge i contenuti che citano gli enti vigilati, li collega a enti e temi di tutela, ne analizza sentiment e tono e li trasforma in indicatori mensili, confrontabili nel tempo e tra enti.

> **Stato:** prototipo funzionante con dati dimostrativi. Non è un servizio in produzione: leggi [Cosa manca](#cosa-manca).

---

## A cosa serve

- **Cogliere per tempo il disagio della clientela:** per esempio un aumento di lamentele su un prodotto, e in quali enti si concentra.
- **Misurare come rispondono gli enti alle richieste dei clienti (le interlocuzioni):** se rispondono, in quanto tempo, con quale esito e se il cliente deve ripetere la richiesta.
- **Confrontare social e stampa, enti e periodi,** e rapportare le interlocuzioni a reclami, esposti e ricorsi.
- **Avere indicatori e report pronti:** dashboard, file mensili e report scaricabili.

## Come funziona

1. **Acquisizione.** Si caricano gli export di Brandwatch, Sprinklr o Apify (CSV, Excel, ZIP, JSON). Per le notizie ci sono anche fonti automatiche RSS e GDELT.
2. **Collegamento a enti e temi.** Ogni contenuto viene collegato agli enti del *Dizionario Enti* e agli ambiti del *Dizionario Tematico*. I post degli utenti e le risposte degli enti vengono ricomposti in interlocuzioni.
3. **Analisi.** Il nome dell'ente viene mascherato, così il giudizio non dipende da chi è citato. Per ogni contenuto si calcolano sentiment su 5 classi con motivazione, tono su 8 valori con confidenza ed evidenze, ambiti di tutela e topic generali. Sulle serie mensili si cercano le anomalie.
4. **Restituzione.** Gli indicatori finiscono in dashboard, report e file mensili.

Senza chiavi AI l'app funziona lo stesso con un classificatore lessicale di ripiego, meno accurato e dichiarato come tale nelle schermate.

## Cosa c'è nell'app

| Sezione | Cosa mostra |
|---|---|
| **Home** | Indicatori sintetici, classifiche degli enti, interlocuzioni, topic di tutela con approfondimento |
| **Social e interazioni** | Post, sentiment, tono, interlocuzioni ed esiti, anomalie |
| **News** | Sentiment nel tempo, ambiti di tutela, parole chiave, topic generali, anomalie |
| **Comparativa** | Social e stampa a confronto |
| **Enti vigilati** | Elenco e scheda del singolo ente |
| **Vista annuale** | Interlocuzioni rapportate ai dati annuali degli enti, ottili e correlazioni |
| **Report** | Report per ente, tematico, periodico e classifica, in PDF, XLSX e CSV |
| **Monitoraggio modelli** *(Supervisor)* | Playground, valutazione con golden set, test di bias, versioni dei modelli |
| **Interscambio flussi** *(Supervisor)* | Caricamento dei dizionari con log, file mensili degli indicatori |
| **Configurazione** *(Supervisor)* | Help online, controlli sui campi, registro di sicurezza, conservazione dei dati |

I profili sono due: **RepTech User** e **RepTech Supervisor**. Nel codice corrispondono ai ruoli `member` e `admin`/`owner`.

Le dashboard hanno filtri comuni (periodo, ente, fonte, versione del modello) e un lettore dei contenuti che mostra il perché di ogni classificazione.

## Cosa manca

Queste parti **non sono nel codice** di questo repo:

- **Accesso federato SAML 2.0** con l'Identity Provider della Banca: oggi l'accesso è con email e password.
- **Scambio flussi con la piattaforma MFT** e acquisizione automatica di anagrafica e ruoli: oggi i file si scaricano e caricano dall'interfaccia.
- **Connettori diretti alle fonti social:** oggi i contenuti social arrivano da export caricati a mano.
- **Ambienti cloud:** il repo descrive l'esecuzione locale con Docker, non l'infrastruttura di produzione, il disaster recovery o la localizzazione dei dati.
- **Modelli addestrati sui dati reali:** il motore in `ml/` prepara corpus, annotazione, golden set e valutazione, ma servono annotatori e dati veri.

Inoltre la demo usa dati sintetici ed enti di fantasia: **le misure ottenute sulla demo non sono una misura della qualità reale.** Il Dizionario Enti reale non è in questo repo.

## Avvio in locale

Servono Docker e Git.

```bash
cp .env.example .env      # compila ADMIN_EMAIL e ADMIN_PASSWORD
docker compose up -d --build
```

| Servizio | Indirizzo |
|---|---|
| App | http://localhost:5300 |
| API | http://localhost:8003 (`/docs` per il riferimento) |
| Database | localhost:5434 |

Senza `ADMIN_EMAIL` e `ADMIN_PASSWORD` in `.env`, `docker compose up` si ferma con un messaggio. Al primo avvio creano l'organizzazione e il suo proprietario. Non tenere `.env` aperto in TextEdit: il salvataggio automatico può sovrascriverlo.

Per i topic generali serve il worker separato, che scarica i modelli e non parte di default:

```bash
docker compose --profile ml up -d ml-worker
```

### Dati dimostrativi

Compila anche `REPTECH_DEMO_EMAIL` e `REPTECH_DEMO_PASSWORD` in `.env`, poi:

```bash
cd ml
pip install -r requirements-core.txt   # solo la prima volta
set -a && . ../.env && set +a
python -m reptech_ml.demo_seed --reset
```

Crea il progetto "RepTech demo" con enti di fantasia ed export sintetici. Copione e limiti da dichiarare sono in [`docs/reptech/demo.md`](docs/reptech/demo.md).

Per ricaricare gli stessi dati della demo di settembre 2026, usa il pacchetto in [`demo/snapshot/`](demo/snapshot/README.md).

## Struttura del codice

| Cartella | Contenuto |
|---|---|
| `backend/app/reptech/` | Dizionari, pipeline, classificazione, interlocuzioni, indicatori, report, conservazione dei dati |
| `backend/app/api/` | API, comprese `reptech.py` e `reptech_monitor.py` |
| `frontend/src/components/reptech/` | Schermate RepTech |
| `ml/reptech_ml/` | Strumenti offline: corpus, annotazione, golden set, valutazione a punti RDI |
| `docs/reptech/` | Demo, metodologia del tono, linee guida di annotazione, test end-to-end |
| `docs/superpowers/` | Progetti e piani di sviluppo |

**Tecnologie:** FastAPI, SQLAlchemy, Postgres e Polars nel backend; React, TypeScript, Vite e Tailwind nel frontend; LiteLLM per i modelli AI; BERTopic per i topic generali.

> RepTech è nato dentro Research.Insight, una piattaforma di social listening, e ne eredita import, autenticazione e infrastruttura. Per questo nel codice restano pannelli di listening e nomi tecnici come il database `research_insight`.

## Test

```bash
cd backend && pip install -r requirements.txt pytest
pytest -o addopts=""
cd ../frontend && npm ci && npx vitest run
cd ../ml && pip install -r requirements-core.txt && pytest -o addopts=""
```

I test usano SQLite e non fanno chiamate AI reali. La CI su GitHub esegue backend, frontend e `ml`, e prova su Postgres anche la suite e le migrazioni da zero.

## Le versioni in questo repo

| Dove | Cosa contiene |
|---|---|
| `main` | RepTech dalla PR #3 di `research-insight` (commit `fe825e0`, 30/09/2026), reso autonomo. **È la versione da usare** |
| branch `archivio/ultimo-sviluppo-reptech`, tag `archivio-reptech-2026-10-30` | Copia di `research-insight` fino al 30/10/2026. Solo archivio: contiene anche Research.Insight |

I due progetti sono separati: nessuna sincronizzazione automatica.

## Documenti di gara

Capitolato, offerta ed evidenze **non sono in questo repo** e non vanno copiati qui. Stanno su Google Drive: la mappa è in [`docs/reptech/materiali-drive.md`](docs/reptech/materiali-drive.md).

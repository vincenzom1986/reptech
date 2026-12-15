# RepTech — preparazione e copione della demo

Dati **dimostrativi**: enti di fantasia (`ml/data/demo/enti_demo.json`, nessun ABI/P.IVA reale),
testi sintetici generati da `ml/reptech_ml/synthetic.py`. Non usare dati reali senza il via libera legale.

## 1. Istanza

```bash
cp backend/.env.example .env           # poi valorizzare almeno quanto segue
# BRAND_NAME=RepTech
# BRAND_TAGLINE=vigilanza di tutela · social e news
# REPTECH_REPORT_TEMPLATE=/app/config/modello-report.json   (facoltativo, vedi §4)
# LOGIN_NOTICE_TITLE="Condizioni d'uso del servizio"   (banner nella pagina di accesso)
# LOGIN_NOTICE_TEXT="Il servizio è riservato al personale autorizzato…"
# LOGIN_NOTICE_REQUIRE_ACCEPT=true                      (accettazione esplicita, registrata)
docker compose up -d --build           # db + backend (:8003) + frontend (:5300)
docker compose --profile ml up -d ml-worker   # topic generali (BERTopic) e giri RDI
```

- **Owner iniziale**: `ADMIN_EMAIL` / `ADMIN_PASSWORD` nell'ambiente del backend al primo avvio
  (in un override compose NON versionato, come `docker-compose.local*.yml`).
- **Chiave LLM**: in *Amministrazione › Modelli AI › Connessioni* (per organizzazione). Senza chiave il sentiment usa il
  classificatore lessicale di ripiego e l'interfaccia lo dichiara: per la demo serve una chiave.
- **Modello di embedding** del worker: `paraphrase-multilingual-MiniLM-L12-v2` per i topic generali
  (`TOPIC_EMBEDDING`) è già nell'immagine (`backend/Dockerfile.ml`, volume `hfmodels`), insieme a E5
  multilingue large per i giri RDI. Senza modello di embedding: `TOPIC_EMBEDDING=tfidf`.
- Nome e sottotitolo si cambiano senza ricompilare (`GET /branding` legge `BRAND_NAME`/`BRAND_TAGLINE`).
- Il menu ha quattro gruppi: Dashboard (tutti), Monitoraggio dei modelli, Interscambio Flussi e Amministrazione (solo Supervisor). Il vecchio prodotto «listening» (selettore dei progetti, Dati/Dashboard/Temi/Chiedi ai dati/Report) è nascosto: torna con `FEATURE_LISTENING=true` nel backend.

## 2. Dati dimostrativi in un comando

```bash
cd ml && pip install -r requirements-core.txt      # una volta
REPTECH_DEMO_PASSWORD='…' python -m reptech_ml.demo_seed \
    --url http://localhost:8003 --email owner@esempio.it --reset
```

Crea il progetto **"RepTech demo"** (con `--reset` lo elimina e lo ricrea: così si riparte da zero
prima di ogni sessione), carica i dizionari con "Applica subito", importa ~2.400 contenuti su 12 mesi
e attende l'arricchimento (pochi secondi col lessicale, qualche minuto con un LLM). La run dei topic
generali viene accodata al worker ML (~1 minuto). Opzioni: `--users` (volume), `--months`, `--seed`,
`--name`, `--no-wait`. Se l'istanza mostra condizioni d'uso da accettare al login, lo script si ferma
e chiede di rilanciarlo con `--accept-notice` (dopo averle lette): non le accetta in automatico.

Cosa contiene il dataset (per sapere dove guardare):
- 6 enti di fantasia (banche, istituto di pagamento, IMEL, BCC) con statistiche 2024-2026;
- reclami espliciti (@account) e impliciti (solo nome), risposte dell'ente con e senza metadati di
  thread, **seguiti** (ringraziamenti, "ancora nulla", conferme dell'ente), reiterazioni entro 7 giorni;
- post istituzionali e **repost** degli enti; utenti che scrivono a **più enti**;
- **un'ondata negativa** sul primo ente circa un mese e mezzo prima della fine: articoli su truffe
  via sms + picco di interlocuzioni e un post virale → anomalie News e Social;
- articoli ripresi identici (duplicati), rassegne stampa (escluse), post istituzionali degli enti.

## 3. Copione (≈20 minuti)

| # | Sezione | Cosa mostrare | Requisiti |
|---|---|---|---|
| 1 | Accesso | Ruoli: RepTech User vs Supervisor (sezioni in più per il Supervisor) | RF-WEB-RUO-OBB-001/002 |
| 2 | Interscambio Flussi › Upload dizionari | Dizionari Enti/Tematico: validazione, regola del giorno 10, cestino, log | RF-DIZ, RF-WEB-INTER-OBB-001/002 |
| 3 | Home | Classifiche enti per volume e % negativi, interlocuzioni esplicite senza risposta vs reclami; clic su un topic → approfondimento | RF-WEB-DASH-HOME |
| 4 | Social | Post espliciti/impliciti, sentiment, repost/like, **anomalie**, interlocuzioni, reiterazioni, risposte e tempi, **esito positivo e tempi di risoluzione**, topic generali anche sulle interlocuzioni; **post degli enti** (repost esclusi, verso utenti specifici, risposte a privati, citazioni @), **utenti che scrivono a più enti**, repost/like e topic con evidenza degli utenti privati; lettore con risposta ed esito abbinati | RF-WEB-DASH-SOC, RF-SOCIAL-OBB-012…015, RF-SOCIAL-QUAN-002 |
| 5 | News | Articoli su tematiche di tutela, **anomalie** (ondata), ambiti → parole chiave → articoli dal più negativo, topic generali | RF-WEB-DASH-NEWS, RF-NEWS |
| 6 | Comparativa | Post vs articoli nel tempo (due assi), sentiment per canale/testata | RF-WEB-DASH-COMP |
| 7 | Enti vigilati | Tabella con risposte ed esito; scheda ente + **Report annuale** in PDF | RF-WEB-DASH-GEN |
| 8 | Vista annuale | Interlocuzioni vs reclami/esposti/ricorsi per 100.000 rapporti, mediane, ottili, 3 anni | RF-WEB-DASH-VIS |
| 9 | Report | I 4 report in PDF/Excel/CSV con i filtri correnti | RF-WEB-DASH-GEN-OBB-004 |
| 10 | Monitoraggio dei modelli | Playground (testo mascherato, motivazione), batch Excel, Valutazione su dataset (scheda «Modello in produzione»: golden), Bias, Modelli e retraining (versioni e attivazione) | RF-IA-MON, RF-IA-RETR, RF-IA-MOD |
| 11 | Interscambio Flussi › Download indicatori | File mensili degli indicatori social e news (Excel con legenda, CSV) | RF-WEB-INTER-OBB-003/004 |
| 12 | Amministrazione › Acquisizione dati | Import export BW/Sprinklr (wizard di mappatura), fonti automatiche RSS/GDELT/Apify | RF-SOCIAL-OBB-001, RF-NEWS-OBB-001 |
| 13 | Aiuto + Amministrazione | Pulsante «Aiuto» in ogni sezione (testo diverso per User/Supervisor); in Amministrazione (Help online, Controlli sui campi) il Supervisor modifica il testo e una regola di un campo (es. ricerca nei contenuti: minimo 5 caratteri + messaggio) → l'utente vede subito il nuovo messaggio; «Ripristina» | RNF-ACC-OBB-003/005 |
| 15 | Sicurezza | Banner con accettazione delle condizioni d'uso al login; tentativo con password errata → messaggio con la politica di blocco; Amministrazione › Registro di sicurezza: evento fallito, allarmi 24 h, «Verifica integrità», CSV | RNF-SEC-OBB-010/011/012, RNF-PRIV-OBB-003 |
| 14 | Accessibilità | Navigazione da tastiera («Vai al contenuto», Esc chiude l'aiuto), grafici con tabella equivalente per screen reader, esito dell'audit automatico | RNF-ACC-OBB-001/002 |

Filtri utili durante la demo: periodo sul mese dell'ondata, ente = primo ente, sentiment negativo.

## 4. Modello dei report PDF

Copiare `docs/reptech/modello-report.example.json`, adattarlo (intestazione, piè di pagina,
classificazione, colore, percorso del logo PNG) e montarlo nel container del backend, per esempio
con un override compose `volumes: ["./config:/app/config:ro"]` e
`REPTECH_REPORT_TEMPLATE=/app/config/modello-report.json`.

## 5. Accessibilità: audit automatico

Con l'istanza avviata e i dati demo caricati (serve `playwright` nel Python usato e `npm ci` nel
frontend, che installa `axe-core`):

```bash
A11Y_URL=http://localhost:5300 A11Y_EMAIL=demo@reptech.local A11Y_PASSWORD="$REPTECH_DEMO_PASSWORD" \
  A11Y_PROJECT="RepTech demo" python scripts/a11y_audit.py --json a11y.json
```

Controlla con axe-core i criteri WCAG 2.0 e 2.1 livello A/AA su accesso, tutte le sezioni RepTech,
i due pannelli di Configurazione e il pannello Aiuto. Esito al 25/09/2026: **0 violazioni**
(prima degli interventi: 4 tipi, soprattutto contrasto dei colori).

## 6. Limiti da dichiarare

- Dati sintetici: i testi sono ripetitivi, le metriche di qualità sui dati demo non sono significative
  (il classificatore lessicale "vince" perché i testi usano il suo vocabolario).
- L'esito delle interlocuzioni si vede solo se la conversazione prosegue in pubblico; quanto avviene
  in privato è dichiarato come tale.
- Accessibilità: l'audit automatico copre le regole verificabili da software (circa metà dei criteri
  WCAG); la prova manuale con JAWS (RNF-ACC-OBB-002) e i browser Firefox/Edge (RNF-ACC-OBB-006)
  vanno eseguiti su una postazione Windows prima del collaudo: qui è stato verificato solo Chromium.
- I PDF dei report non sono ancora "tagged PDF" (RNF-ACC-QUAN-002, migliorativo): i contenuti sono
  comunque disponibili anche in Excel/CSV, formati accessibili.
- Accesso federato SAML 2.0 (RNF-ID): realizzato («Accedi con l'account della Banca», vedi
  `docs/reptech/servizio.md`), ma mai provato con un Identity Provider reale; la verifica della firma
  XML, scritta nel programma, va sottoposta a revisione di sicurezza.
- Ampiezza delle fonti (≥3 fonti social, ≥100 testate) = contratto con il fornitore dei dati
  (Brandwatch/Sprinklr), non una funzione del software.

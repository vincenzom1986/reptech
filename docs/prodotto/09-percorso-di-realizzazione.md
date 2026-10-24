# Percorso di realizzazione — Research.Insight

**Versione documento:** 2026-10-24
**Documenti collegati:** [PRD](01-PRD.md) · [5W1H](02-5W1H.md) · [SRS](03-SRS.md) · [Requisiti funzionali](04-requisiti-funzionali.md) · [Requisiti non funzionali](05-requisiti-non-funzionali.md)

Questo documento risponde a una domanda: **come si costruisce un prodotto come Research.Insight, dall'idea all'app che gira, passo dopo passo?** Propone tre strade diverse. Tutte seguono le stesse cinque tappe, ma con persone, strumenti e costi diversi.

Le cinque tappe sono sempre queste:

| Tappa | Domanda a cui risponde |
|---|---|
| 1. Ideazione | Che problema risolvo, per chi, e cosa NON faccio? |
| 2. Funzionalità | Quali compiti servono, in che ordine, qual è il primo pezzo che funziona da capo a fondo? |
| 3. Architettura | Con quali tecnologie, come si parlano, dove stanno i dati? |
| 4. Sviluppo | Come si scrive il codice senza perdersi, e come so che è giusto? |
| 5. Deploy e operazioni | Come lo metto online, lo tengo acceso, lo pago e lo mantengo? |

Un termine tecnico, la prima volta che compare, è spiegato in una riga. Il glossario in fondo raccoglie le parole chiave.

---

## Prima di scegliere: i concetti che valgono per tutte e tre le strade

- **Fuori perimetro (out of scope):** l'elenco esplicito di ciò che non si fa ora. Protegge dall'esplosione delle richieste. Per Research.Insight oggi: scraping proprietario dei social, streaming in tempo reale, app mobile, CRM/ERP, traduzione automatica.
- **Grafo dei compiti:** l'albero che scompone la visione in compiti piccoli. La radice è "capire cosa si dice di un brand"; i rami sono "importare", "pulire", "misurare", "spiegare", "esportare"; le foglie sono compiti da mezza giornata.
- **Proiettile tracciante:** una funzione minima completa da un capo all'altro, costruita per prima. Per Research.Insight è stata: *carico un CSV → vedo il numero di mention*. Brutta, ma attraversa tutti gli strati (interfaccia, logica, database). Dimostra che il tubo è collegato prima di decorarlo.
- **Criteri di accettazione:** come capisci che un compito è finito e giusto, nel formato "dato… quando… allora…". Esempio reale: *dato un export Brandwatch con 7 righe di preambolo, quando lo carico, allora il wizard propone le 5 colonne chiave senza che io tocchi nulla.*
- **Prompt di generazione del progetto:** il brief strutturato (panoramica, stack, frontend, struttura, sicurezza, errori) per creare lo scheletro dell'app. È la prima cosa da scrivere quando si lavora con un agente.
- **Scaffolding:** lo scheletro iniziale (cartelle, file base) generato in automatico a partire dal brief.

---

## Soluzione A — "Solo builder con Claude Code"

**Per chi è:** una persona sola, non programmatrice, che costruisce con gli agenti. Obiettivo: uno strumento interno che funziona, in poche settimane, con costi minimi.

**In una frase:** un'app semplice, un solo tenant, deploy su un servizio gestito, l'agente fa quasi tutto il codice e tu fai il product manager.

### 1. Ideazione (1 settimana)

1. Scrivi il problema in tre righe: "Gli export di Brandwatch sono tabelle da 100 colonne; passo ore in Excel per avere un trend e un sentiment."
2. Compila il 5W1H in una pagina (chi, cosa, quando, dove, perché, come).
3. Scrivi un PRD di due pagine: utenti, 3 obiettivi misurabili, fuori perimetro.
4. **Fuori perimetro esplicito:** niente login multiutente, niente AI costosa, niente connettori API, niente RepTech. Un file alla volta.
5. Criterio di uscita: una persona del team legge il PRD e capisce cosa avrà tra un mese.

### 2. Funzionalità (2 giorni)

Grafo dei compiti ridotto all'osso:

```
Capire cosa si dice del brand
├─ Importare un CSV/XLSX         (foglia: leggere il file, mappare 5 colonne)
├─ Pulire                         (foglia: scartare righe senza testo o data)
├─ Misurare                       (foglie: volume per settimana, sentiment %, top canali)
├─ Spiegare                       (foglia: 1 sintesi AI on-demand, opzionale)
└─ Esportare                      (foglia: CSV filtrato)
```

**Proiettile tracciante:** carico un CSV → vedo "N mention" in pagina. Si fa il primo giorno.
**Priorità:** import → 3 grafici → export. L'AI arriva solo se avanza tempo.

### 3. Architettura

| Pezzo | Scelta | Perché |
|---|---|---|
| Stack | Python + Streamlit (o FastAPI + un frontend minimo) + SQLite | Un linguaggio solo, zero build frontend |
| Frontend | Pagine generate dal framework | Niente React da imparare |
| Backend | Funzioni Python pure (Polars per i file) | Testabili, l'agente le scrive bene |
| Database | SQLite in un file | Zero amministrazione; basta fino a ~1 milione di righe |
| Sicurezza | Password unica dell'app + HTTPS del servizio | È interno |
| Errori | Messaggi in italiano in pagina + log su file | Per capire cosa succede |
| Dati | Record originale salvato intero (`raw`) accanto ai campi puliti | Si può sempre ricalcolare |

### 4. Sviluppo (3-4 settimane)

1. **Prompt di generazione del progetto.** Un brief con sei sezioni: panoramica (3 righe), stack (la tabella sopra), frontend (3 pagine: Dati, Dashboard, Export), struttura (cartelle `app/`, `tests/`, `data/`), sicurezza (password, niente segreti nel codice, `.env`), errori (ogni errore mostrato in italiano, mai uno stack trace all'utente).
2. **Scaffolding.** L'agente genera lo scheletro; tu lo avvii e vedi una pagina vuota. Primo commit.
3. **Proiettile tracciante** entro il giorno 2.
4. **Un compito alla volta, con TDD.** TDD = scrivi prima il test che fallisce, poi il codice che lo fa passare. Per ogni foglia del grafo, i criteri di accettazione:
   - *Dato* un CSV con colonne "Date, Text, Sentiment", *quando* lo carico, *allora* vedo 3 colonne mappate e il conteggio righe.
   - *Dato* un file senza colonna data, *quando* lo carico, *allora* vedo l'avviso "manca la data" e niente si rompe.
5. **Review:** a fine giornata chiedi all'agente una revisione del codice scritto quel giorno. Tu leggi solo il riassunto.
6. **Documentazione:** un `README.md` con "come si avvia" e "come si carica un file", aggiornato a ogni funzione.

### 5. Deploy e operazioni

- **Dove:** un PaaS (servizio che fa girare l'app per te, come Railway, Render o Fly.io). Un comando, un URL.
- **CI:** CI = ogni volta che salvi su GitHub, i test girano da soli. Un file di GitHub Actions da 20 righe.
- **Osservabilità:** i log del PaaS, più una pagina `/health` che risponde "ok".
- **Backup:** il file SQLite copiato ogni notte su uno storage cloud (uno script da 10 righe).
- **Costi:** 5-20 €/mese il PaaS, 0-30 €/mese di AI se la usi. Claude Code secondo il piano.
- **Billing:** non serve, è interno.
- **Manutenzione:** 2 ore a settimana per aggiornare dipendenze e sistemare i file strani.

### Bilancio

| | |
|---|---|
| Tempi | 5-7 settimane in tutto |
| Persone | 1 (tu) + agenti |
| Costi | < 100 €/mese |
| Rischi | Scala poco (un solo utente, file medi); con 500k righe SQLite rallenta; nessuna separazione tra clienti; la qualità dipende da quanto bene scrivi criteri e prompt |
| Cosa guadagni | Velocità, costi minimi, impari tutto il ciclo |
| Cosa perdi | Multi-tenant, AI avanzata, RepTech, vendibilità esterna |

---

## Soluzione B — "Team piccolo SaaS"

**Per chi è:** 2-4 persone che vogliono un prodotto vendibile a più clienti. È la strada che Research.Insight ha di fatto percorso: FastAPI + React + PostgreSQL, multi-tenant, CI, cache, AI provider-agnostica.

**In una frase:** stesso cuore della A, ma ogni cliente ha la sua organizzazione isolata, ci sono ruoli e chiavi AI per-org, la dashboard risponde in meno di due secondi e si può fatturare.

### 1. Ideazione (2 settimane)

1. Interviste a 5 utenti veri (analisti, communication manager). Cosa fanno oggi in Excel? Dove perdono ore?
2. 5W1H e PRD come nel [PRD reale](01-PRD.md): utenti, obiettivi con metrica, modello di business (prezzo per mention al mese e per utente).
3. **Fuori perimetro esplicito:** quello del PRD reale, più "niente RepTech" nella prima versione.
4. Decisione legale sulle fonti: solo export forniti dall'utente e fonti conformi (RSS, GDELT). Niente scraping. Questa decisione protegge il prodotto in vendita.
5. Criterio di uscita: PRD approvato da chi paga e da chi usa.

### 2. Funzionalità (1 settimana)

Grafo dei compiti con sei rami, ognuno con 3-8 foglie (vedi i [requisiti funzionali](04-requisiti-funzionali.md), che ne sono la versione numerata):

```
Research.Insight
├─ Import (RF-IMP)      riconoscimento formato, wizard mappatura, duplicati, spam, BW grezzi, JSON Apify
├─ Progetti e accesso   org, ruoli, login, inviti, chiavi AI per org
├─ Dashboard (RF-DASH)  KPI, volume e picchi, sentiment, canali, influencer, word cloud, filtri globali
├─ Temi (RF-TEMI)       tassonomia AI, grafo, materializzazione
├─ AI (RF-AI)           insight, peak summary, sentiment mancante, modello org-aware
└─ Export (RF-EXP)      CSV streaming, XLSX, PPTX
```

**Proiettile tracciante:** utente loggato → crea progetto → carica CSV → vede 1 KPI nella Dashboard. Attraversa auth, ingest, DB, analytics, frontend.
**Priorità:** import → dashboard base → auth/multi-tenant → temi → AI → export → billing. Le performance si progettano dal primo giorno ("lazy, cache, mai rallentare il primo paint").

### 3. Architettura

| Pezzo | Scelta | Perché |
|---|---|---|
| Stack | FastAPI + SQLAlchemy 2.0 + PostgreSQL 16; React + TypeScript + Vite + Tailwind + shadcn/ui; Polars; LiteLLM | È lo stack reale: Python per i dati, React per una UI ricca, Postgres per il multi-tenant |
| Frontend | SPA (una pagina che cambia contenuto senza ricaricare) con componenti riusabili, grafici Recharts | Dashboard interattiva |
| Backend | API REST, moduli per area (`ingest/`, `metrics/`, `ai/`, `exports/`), funzioni pure + versione SQL con parità byte-identica | Testabile e veloce |
| Database | Postgres con migrazioni Alembic additive; tabelle materializzate (`mention_theme`, `metrics_daily`) per la velocità | Un DB solo, `org_id` su tutto |
| Sicurezza | Sessioni server-side, cookie httpOnly, bcrypt, 404 cross-org, chiavi AI cifrate, fail-fast in prod se mancano segreti | Isolamento tra clienti |
| Errori | 500 senza stack trace (`{detail, request_id}`), log JSON, `/ready` distinto da `/health` | Diagnosi senza esporre segreti |
| Dati | Schema canonico (`FIELD_TYPES`) + `raw` intero; cache LRU con chiave che include versione dati/tassonomia/config | Ricalcolabile e invalidazione automatica |

### 4. Sviluppo (4-6 mesi per l'MVP vendibile)

1. **Prompt di generazione del progetto** (sei sezioni). Esempio della sezione "sicurezza": "multi-tenant app-level con `org_id` su ogni tabella; ogni endpoint di progetto passa da un unico controllo `_require_project`; segreti solo in `.env`; mai log di header, cookie o body".
2. **Scaffolding:** monorepo `backend/` + `frontend/` + `docker-compose.yml`; primo avvio con un progetto vuoto.
3. **Proiettile tracciante** nella settimana 1.
4. **Lavoro per ondate.** Ogni ondata: spec breve → piano a compiti → implementazione con TDD → review → smoke su Postgres reale → merge. Criteri di accettazione reali:
   - *Dato* un batch di 10 file da 22 MB, *quando* lo carico, *allora* l'anteprima arriva in meno di 25 s.
   - *Dato* un progetto con reach presente in meno del 15% dei post, *quando* apro gli indici, *allora* l'indice di Visibilità ridistribuisce il peso della reach e la card lo dice.
   - *Dato* un utente dell'org A, *quando* chiede un progetto dell'org B, *allora* riceve 404.
5. **Review a due livelli:** per ogni compito (specifica + qualità) e una finale sull'intero ramo. La review finale coglie bug di sistema (freschezza, mutazioni in-place) che quelle per-compito non vedono.
6. **Documentazione viva:** `CLAUDE.md`/`AGENTS.md` con le note per gli agenti, `docs/prodotto/` con PRD, SRS, requisiti, audit.

### 5. Deploy e operazioni

- **Container:** Docker Compose con `db`, `backend`, `frontend` (Nginx che serve la SPA e fa da proxy a `/api/`).
- **CI:** GitHub Actions: suite backend su Postgres reale + migrazioni su DB vuoto + test e build frontend, a ogni push e pull request.
- **Osservabilità:** log JSON, `X-Request-ID` su ogni richiesta, `/ready` che fa `SELECT 1`. Poi un collettore esterno (es. Grafana/Loki) quando ci sono clienti.
- **Backup:** dump Postgres notturno su storage cifrato, prova di ripristino una volta al mese.
- **Costi:** una VM o un PaaS con Postgres gestito: 50-200 €/mese; AI: variabile, da ribaltare sui clienti con chiavi per-org.
- **Billing:** Stripe o simile, piani per mention/mese e per utente. È l'ultimo pezzo prima della vendita.
- **Manutenzione:** 1 giorno a settimana: dipendenze, bug, audit periodici (funzionale, UX, "cosa togliere").

### Bilancio

| | |
|---|---|
| Tempi | 4-6 mesi per l'MVP vendibile; poi ondate di 1-2 settimane |
| Persone | 2-4: un product owner (anche non programmatore), 1-2 sviluppatori, 1 designer part-time |
| Costi | 50-200 €/mese infrastruttura + AI + stipendi/consulenze |
| Rischi | Complessità che cresce (cache, materializzazioni); performance sui dataset grandi; la parità pura/SQL va protetta con test; il billing arriva tardi |
| Cosa guadagni | Un prodotto vendibile, isolamento tra clienti, dashboard veloce, AI con qualsiasi provider |
| Cosa perdi | Semplicità; serve disciplina (review, smoke su Postgres) |

---

## Soluzione C — "Enterprise / RegTech"

**Per chi è:** un ente regolatore o una grande organizzazione che compra il modulo RepTech: monitoraggio della reputazione digitale dei soggetti vigilati, con indicatori standardizzati, tracciabilità e conformità.

**In una frase:** la B più un modulo verticale con dizionari ufficiali, pipeline di arricchimento, interlocuzioni, reportistica, registro di sicurezza immutabile, conservazione dei dati, accessibilità WCAG e installazione on-premise o su cloud italiano.

### 1. Ideazione (1-2 mesi)

1. Si parte da un **capitolato** (il documento di gara con i requisiti numerati, es. RF-SOCIAL-OBB-014). Ogni requisito diventa una riga della matrice di tracciabilità: requisito → funzione → test.
2. 5W1H e PRD derivano dal capitolato, non dalle interviste.
3. **Fuori perimetro esplicito:** tutto ciò che il capitolato non chiede, scritto nero su bianco, e i "migliorativi" (es. analisi del tono) separati dagli obbligatori.
4. **Bloccanti non-codice da aprire subito:** parere legale su ToS/GDPR, annotatori per i golden set, dizionario degli enti reale, ambiente di hosting (on-premise o cloud nazionale).
5. Criterio di uscita: matrice di tracciabilità firmata.

### 2. Funzionalità (2 settimane)

Grafo dei compiti a due livelli: il ramo "listening" della B più il ramo RepTech:

```
RepTech
├─ Dizionari (tematico, enti)     regola del giorno 10, storico, versioni in vigore
├─ Pipeline                       enti/fonte/ruolo → classificazione → topic → interlocuzioni → esito
├─ Viste                          Home, Social, News, Comparativa, Enti, Vista annuale
├─ Supervisor                     monitoraggio modelli, interscambio flussi, configurazione
├─ Report                         ente, tematico, periodico, classifica (PDF/XLSX/CSV)
└─ Conformità                     registro di sicurezza, blocco account, banner, conservazione dati, WCAG
```

**Proiettile tracciante:** carico un dizionario enti → carico un export → un post viene abbinato a un ente e classificato → compare nella Home. Attraversa dizionari, pipeline, DB, viste.
**Priorità:** quella del capitolato (obbligatori prima dei migliorativi), e dentro gli obbligatori quelli che sbloccano gli altri (dizionari → pipeline → viste).

### 3. Architettura

| Pezzo | Scelta | Perché |
|---|---|---|
| Stack | Quello della B + `app/reptech/` (core puro condiviso con il pacchetto `ml/` di ricerca) + worker separato per il topic modelling (BERTopic) | Produzione e ricerca usano lo stesso codice |
| Frontend | Stesso, con componenti RepTech, `ChartA11y` (tabella nascosta per lettori di schermo), help online modificabile | Accessibilità WCAG 2.1 AA |
| Backend | Job con slot esclusivo per progetto (mai due scritture insieme), registro modelli con predizioni per modello, filtro `model` nelle API | Confrontare versioni dei modelli |
| Database | Tabelle RepTech con cascade esplicito; trigger Postgres anti-modifica sul registro di sicurezza | Immutabilità |
| Sicurezza | Catena di hash SHA-256 sugli eventi, blocco account, banner di accesso versionato, ruoli Supervisor, SSRF guard sulle fonti | Audit e conformità |
| Errori | Tutto in italiano, 422 con messaggi comprensibili, regole sui campi configurabili | Collaudo con l'ente |
| Dati | Pseudonimizzazione HMAC degli autori nei dataset di addestramento; retention per progetto con purge a blocchi | GDPR |

### 4. Sviluppo (6-9 mesi)

1. **Prompt di generazione del progetto** con una settima sezione: **conformità** (requisiti numerati, accessibilità, registro, conservazione).
2. **Scaffolding** sul codice esistente della B: nuovo pacchetto `reptech/`, `projects.kind = reptech`, sidebar dedicata.
3. **Proiettile tracciante** con dati demo di fantasia (mai enti reali inventati).
4. **Ondate per area del capitolato** con criteri di accettazione citati per ID:
   - *Dato* un dizionario caricato il 12 del mese, *quando* arrivano contenuti del 15, *allora* vale ancora la versione precedente (regola del giorno 10).
   - *Dato* un'interlocuzione con risposta dell'ente, *quando* entro 14 giorni l'utente scrive "risolto, grazie", *allora* l'esito è positivo.
   - *Dato* qualsiasi evento di sicurezza, *quando* provo a modificarlo, *allora* il database rifiuta.
5. **Review + smoke con dati realistici obbligatorio:** tre bug reali sono emersi solo così (risposte dell'ente scartate come duplicati, topic determinati dal nome dell'ente, topic non riapplicati allo storico).
6. **Documentazione contrattuale:** runbook di demo, metodologia (es. tono), linee guida di annotazione generate dalla stessa sorgente del prompt, matrice di tracciabilità.

### 5. Deploy e operazioni

- **Container:** come la B, più il servizio `ml-worker` sotto profilo opzionale (serve una macchina con più RAM).
- **Dove:** on-premise o cloud nazionale (es. Aruba) secondo contratto; `APP_ENV=prod` con fail-fast se mancano chiave di cifratura e SMTP.
- **CI:** come la B, più il job `ml` (test di ricerca) e l'audit WCAG automatizzato (axe-core con Playwright).
- **Osservabilità:** log JSON verso il SIEM dell'ente (il sistema che raccoglie gli eventi di sicurezza), alert sugli eventi anomali, registro consultabile ed esportabile.
- **Backup:** giornaliero + conservazione a lungo termine secondo contratto; prova di ripristino trimestrale.
- **Costi:** licenza + canone; infrastruttura dedicata (server con GPU per gli embedding o CPU potenti); 2-3 persone a tempo pieno in sviluppo, 1 in esercizio.
- **Billing:** contrattuale (licenza annuale), non a consumo.
- **Manutenzione:** SLA (accordo sui tempi di risposta ai guasti), collaudo formale, postazione Windows con JAWS e Firefox/Edge per l'accessibilità.

### Bilancio

| | |
|---|---|
| Tempi | 6-9 mesi dopo la B |
| Persone | 3-5 + legale, annotatori, referente dell'ente |
| Costi | Decine di migliaia di euro/anno tra persone e infrastruttura |
| Rischi | Requisiti vincolanti, bloccanti fuori dal codice (legale, dizionari, hosting), modelli da validare con golden set, accessibilità da collaudare su postazioni reali |
| Cosa guadagni | Un contratto pluriennale, un prodotto difendibile, conformità dimostrabile |
| Cosa perdi | Agilità; ogni cambiamento passa dalla tracciabilità |

---

## Confronto

| | A · Solo builder | B · Team piccolo SaaS | C · Enterprise / RegTech |
|---|---|---|---|
| Obiettivo | Strumento interno | Prodotto vendibile | Contratto con ente |
| Persone | 1 + agenti | 2-4 | 3-5 + esterni |
| Tempo all'uso | 5-7 settimane | 4-6 mesi | 6-9 mesi dopo B |
| Stack | Python + SQLite + PaaS | FastAPI + React + Postgres + Docker | B + reptech + ml-worker + on-premise |
| Multi-tenant | No | Sì | Sì |
| AI | Opzionale, una chiamata | Provider-agnostica, chiavi per org | + registro modelli, golden set, bias test |
| Conformità | HTTPS | Isolamento org, segreti, log | + audit immutabile, retention, WCAG |
| Costo mensile | < 100 € | 50-200 € + persone | Infrastruttura dedicata + persone |
| Rischio principale | Non scala | Complessità | Bloccanti non-codice |

## Raccomandazione per Vincenzo

Il codice esistente **è già la soluzione B con il modulo della C**. Non va rifatto: va governato. Il percorso che consiglio innesta le tappe sull'esistente.

1. **Ideazione, adesso:** i documenti 01-05 sono il PRD e i requisiti. Manca una sola decisione scritta: il **profilo legale delle fonti** (solo export e connettori conformi, niente scraping). Scriverla nel PRD chiude per sempre la domanda "e la sezione Fonti?".
2. **Funzionalità, prossime 4 settimane:** usare i tre audit (06, 07, 08) come grafo dei compiti. Ordine: dati sbagliati (filtro brand, mapping Brandwatch, classifiche sporche) → stabilità (memoria Docker, VACUUM, conteggio mention) → UX (parte alta della Dashboard, barra filtri, temi leggibili).
3. **Architettura:** invariata. Una regola da aggiungere: ogni nuovo connettore salva la **fonte** su ogni dataset e ha un test con un record reale.
4. **Sviluppo:** continuare per ondate con spec → piano → TDD → review finale sull'intero ramo → smoke su Postgres. Ogni ondata aggiorna `docs/prodotto/`.
5. **Deploy e operazioni, per vendere all'esterno:** (a) hosting con Postgres gestito e backup provato; (b) **billing (M5.3)**, l'unico pezzo mancante per la vendita; (c) un collettore di log.
6. **RepTech (C):** tenerlo come modulo a licenza separata; attivare il percorso C solo quando c'è un ente, perché i bloccanti sono fuori dal codice.

In breve: interno subito con la B che c'è già, vendita esterna dopo billing e hosting, C quando arriva il contratto.

## Glossario

| Termine | Significato |
|---|---|
| Fuori perimetro (out of scope) | L'elenco esplicito di ciò che non si fa ora; protegge dall'esplosione delle richieste. |
| Stack | L'insieme di tecnologie scelte. |
| Frontend / Backend / Database | Interfaccia che vedi / logica che lavora dietro / archivio dei dati. |
| Prompt di generazione del progetto | Il brief strutturato (panoramica, stack, frontend, struttura, sicurezza, errori) per creare lo scheletro dell'app. |
| Scaffolding | Lo scheletro iniziale del progetto (cartelle, file base) generato in automatico. |
| Grafo dei compiti | Albero che scompone la visione in compiti piccoli. |
| Proiettile tracciante | Una funzione minima completa da un capo all'altro, costruita per prima. |
| Criteri di accettazione / piano di test | Come capisci che un compito è finito e giusto (formato "dato… quando… allora…"). |
| 5W1H | Chi, cosa, quando, dove, perché, come: le sei domande per descrivere un prodotto. |
| PRD | Product Requirements Document: visione, utenti, obiettivi, fuori perimetro. |
| TDD | Scrivere prima il test che fallisce, poi il codice che lo fa passare. |
| CI | Integrazione continua: i test girano da soli a ogni salvataggio su GitHub. |
| PaaS | Servizio che fa girare l'app per te senza gestire server. |
| Multi-tenant | Più clienti sulla stessa app, ognuno con i suoi dati isolati. |
| Migrazione | Istruzioni numerate che cambiano la forma del database. |
| Cache | Risultati già calcolati tenuti a portata di mano per rispondere subito. |
| Osservabilità | Log, identificativi di richiesta e controlli di salute per capire cosa fa l'app. |
| SLA | Accordo sui tempi garantiti di risposta ai guasti. |
| WCAG | Regole di accessibilità per chi usa lettori di schermo o solo la tastiera. |

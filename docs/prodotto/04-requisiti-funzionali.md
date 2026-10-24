# Requisiti funzionali

Cosa il sistema deve fare. Ogni requisito descrive un comportamento che si può osservare e verificare.

**Stato:** ✅ fatto · ⏳ da fare

---

## RF-IMP — Importazione dati

| ID | Requisito | Stato |
|---|---|---|
| RF-IMP-01 | Accettare file CSV, XLSX, JSON e NDJSON via drag-and-drop, singoli o in batch fino a 512 MB | ✅ |
| RF-IMP-02 | Riconoscere il formato dal contenuto, anche quando l'estensione è sbagliata (es. `.csv` che è un xlsx) | ✅ |
| RF-IMP-03 | Saltare le righe di preambolo dei download Brandwatch e trovare la riga di intestazione | ✅ |
| RF-IMP-04 | Proporre la mappatura delle colonne con template salvati, regole e, solo se mancano campi chiave, LLM | ✅ |
| RF-IMP-05 | Mostrare nel wizard valori d'esempio, confidenza per colonna e campi chiave mancanti | ✅ |
| RF-IMP-06 | Mappare una sola colonna per campo, salvo colonne complementari (es. post e commenti LinkedIn) | ✅ |
| RF-IMP-07 | Ricavare il canale dall'URL quando manca | ✅ |
| RF-IMP-08 | Marcare i duplicati promozionali (stesso autore e testo ≥ 5 volte) e lo spam | ✅ |
| RF-IMP-09 | Importare fonti automatiche RSS e GDELT con deduplica | ✅ |
| RF-IMP-10 | Scaricare le mention dalle API Brandwatch (token personale cifrato, per query e periodo) leggendo reach stimata, follower e interazioni dai campi specifici di ogni piattaforma | ✅ |
| RF-IMP-11 | Riconoscere lo strumento di origine di ogni dataset dalle intestazioni (Brandwatch, Sprinklr, Apify; RSS/GDELT e API dal connettore) e salvarlo su dataset e mention, con chip in Dati ed export CSV | ✅ |

## RF-PRJ — Progetti e organizzazione

| ID | Requisito | Stato |
|---|---|---|
| RF-PRJ-01 | Creare, rinominare ed eliminare progetti (eliminazione con conferma del nome) | ✅ |
| RF-PRJ-02 | Distinguere progetti `listening` e `reptech` | ✅ |
| RF-PRJ-03 | Eliminare un progetto con tutti i dati collegati | ✅ |
| RF-PRJ-04 | Mostrare i contenuti in tabella paginata con totale reale e dettaglio laterale | ✅ |
| RF-PRJ-05 | Sezione Dati con un unico pannello "Arricchisci i dati" (sentiment, stima età, affinamento AI sotto "Opzioni avanzate") e Fonti automatiche richiudibili | ✅ |

## RF-DASH — Dashboard

| ID | Requisito | Stato |
|---|---|---|
| RF-DASH-01 | KPI di volume, sentiment, indice di Visibilità e indice Reputazionale con variazione sul periodo precedente; se la reach copre meno del 15% dei post il suo peso è ridistribuito e la card lo dichiara | ✅ |
| RF-DASH-02 | Volume nel tempo con picchi settimanali e canale trainante | ✅ |
| RF-DASH-03 | Per ogni picco: post rappresentativo con link, tema, formato, concentrazione e sintesi AI su richiesta | ✅ |
| RF-DASH-04 | Sentiment nel tempo con settimane più positiva e più negativa spiegate | ✅ |
| RF-DASH-05 | Interazioni nel tempo con spaccato like / commenti / condivisioni | ✅ |
| RF-DASH-06 | Canali con barra del sentiment | ✅ |
| RF-DASH-07 | Influencer e top autori per impatto (pesi configurabili), senza autori placeholder né firme di sistema (admin, root, redazione, "RSS feed") e senza domini spam; anche i post rappresentativi preferiscono contenuti puliti | ✅ |
| RF-DASH-08 | Domini, tipo media, paese e genere (nascosti se il dato copre meno del 15%; il genere è misurato sui soli autori-persona: canali social o genere dichiarato) | ✅ |
| RF-DASH-09 | Word cloud ed entità (#hashtag, @menzioni), caricate su richiesta | ✅ |
| RF-DASH-10 | "Cosa sta cambiando": KPI periodo su periodo e temi in crescita o in calo | ✅ |
| RF-DASH-11 | "Sintesi per il management" in cima alla Dashboard: mostra l'ultimo insight AI salvato del progetto (stesso testo di Report e PPTX) con pulsante Genera/Rigenera | ✅ |
| RF-DASH-12 | Filtri globali: periodo, canale, brand, escludi spam, escludi duplicati; il brand vale anche su Temi, "Chiedi ai dati" ed export | ✅ |
| RF-DASH-13 | Drill-down degli indici Visibilità e Reputazionale: la data dell'estremo apre il box "Picco" (`GET /analytics/index-peak`) | ✅ |

## RF-TEMI — Temi

| ID | Requisito | Stato |
|---|---|---|
| RF-TEMI-01 | Generare la tassonomia dei temi con LLM su un campione deduplicato, scartando brand tracciati, parole sotto i 4 caratteri e parole che coprono più di metà del campione | ✅ |
| RF-TEMI-02 | Segnalare i temi a bassa diversità (ricorrenze o promo) | ✅ |
| RF-TEMI-03 | Grafo delle connessioni tra temi con zoom, spostamento e sottotemi su richiesta | ✅ |
| RF-TEMI-04 | Grafico a bolle volume × sentiment × reach | ✅ |

## RF-AI — Intelligenza artificiale

| ID | Requisito | Stato |
|---|---|---|
| RF-AI-01 | Generare insight per progetto e permettere di scegliere il modello LLM | ✅ |
| RF-AI-02 | Scegliere il modello predefinito in base ai provider configurati dall'organizzazione; senza chiavi rispondere 409 con messaggio chiaro | ✅ |
| RF-AI-03 | "Chiedi ai dati": domande in linguaggio naturale sul dataset | ✅ |
| RF-AI-04 | Calcolare il sentiment mancante con LLM in background, con avanzamento visibile | ✅ |
| RF-AI-05 | Stimare la fascia d'età degli autori (regole gratuite, affinamento LLM opzionale sui primi N) | ✅ |

## RF-BRAND — Brand tracciati

| ID | Requisito | Stato |
|---|---|---|
| RF-BRAND-01 | Configurare fino a 10 brand con parole chiave | ✅ |
| RF-BRAND-02 | Filtrare per brand dashboard, temi, "chiedi ai dati" ed export; brand sconosciuto → 422 | ✅ |
| RF-BRAND-03 | Confronto tra brand (share of voice) senza LLM | ✅ |

## RF-EXP — Export

| ID | Requisito | Stato |
|---|---|---|
| RF-EXP-01 | Export CSV in streaming e XLSX, rispettando spam, duplicati e brand | ✅ |
| RF-EXP-02 | Presentazione PPTX con grafici di sentiment, interazioni, domini, tipo media, influencer, geo/demografia | ✅ |

## RF-AUTH — Accesso

| ID | Requisito | Stato |
|---|---|---|
| RF-AUTH-01 | Registrazione, verifica email, login, logout, reset password, invito membri | ✅ |
| RF-AUTH-02 | Ruoli owner, admin, membro; alcune funzioni solo admin/owner | ✅ |
| RF-AUTH-03 | Chiavi LLM per organizzazione, gestite da admin/owner | ✅ |
| RF-AUTH-04 | Blocco temporaneo dell'account dopo troppi tentativi falliti | ✅ |
| RF-AUTH-05 | Fatturazione per organizzazione (M5.3) | ⏳ |

## RF-RT — Modulo RepTech

| ID | Requisito | Stato |
|---|---|---|
| RF-RT-01 | Caricare i Dizionari Tematico ed Enti con regola di entrata in vigore (giorno 10, ora di Roma) | ✅ |
| RF-RT-02 | Riconoscere gli enti citati, il tipo di fonte e il ruolo dell'autore | ✅ |
| RF-RT-03 | Classificare il sentiment su testo mascherato verso l'ente | ✅ |
| RF-RT-04 | Rilevare interlocuzioni utente ↔ ente, reiterazioni ed esito | ✅ |
| RF-RT-05 | Pagine Home, Social, News, Comparativa, Enti vigilati, Vista annuale | ✅ |
| RF-RT-06 | Analisi del tono (rabbia, sarcasmo, frustrazione…) con affinamento del sentiment | ✅ |
| RF-RT-07 | Monitoraggio modelli: playground, valutazione su golden set, test di bias, registro versioni | ✅ |
| RF-RT-08 | File mensili di interscambio (XLSX/CSV) | ✅ |
| RF-RT-09 | Report PDF/XLSX/CSV per ente, tema, periodo e classifica | ✅ |
| RF-RT-10 | Registro di sicurezza consultabile ed esportabile | ✅ |
| RF-RT-11 | Politica di conservazione dei dati con cancellazione automatica | ✅ |

# PRD — Product Requirements Document

**Prodotto:** Research.Insight
**Versione documento:** 2026-10-23
**Stack:** FastAPI · SQLAlchemy 2.0 · PostgreSQL · React + TypeScript · Vite · Tailwind
**Documenti collegati:** [5W1H](02-5W1H.md) · [SRS](03-SRS.md) · [Requisiti funzionali](04-requisiti-funzionali.md) · [Requisiti non funzionali](05-requisiti-non-funzionali.md)

---

## 1. Visione

Research.Insight colma il divario tra i grandi export prodotti dagli strumenti di social listening (Brandwatch, Sprinklr, Apify) e le decisioni che i manager devono prendere. Il prodotto importa file eterogenei, li porta in un unico schema canonico e produce analisi, indici reputazionali, sintesi AI e report pronti per il board.

In una frase: **dall'export grezzo all'insight in minuti, non in giorni.**

## 2. Problema

| Oggi, senza il prodotto | Con Research.Insight |
|---|---|
| Export di decine di colonne diverse per ogni strumento | Un solo schema canonico, mapping guidato |
| Ore in Excel a pulire duplicati, spam, autori vuoti | Filtri spam / duplicati / autori placeholder automatici |
| Analytics native limitate e non personalizzabili | Indici di Visibilità e Impatto Reputazionale con pesi configurabili |
| Nessuna spiegazione dei picchi | "Cosa si dice nel picco": post rappresentativo, tema, sintesi AI |
| Report costruiti a mano | Export CSV, XLSX, PPTX e (RepTech) PDF |

## 3. Utenti target

| Persona | Bisogno principale |
|---|---|
| **Analista reputazionale** | Importare export BW/Sprinklr e ottenere insight profondi senza scrivere query |
| **Communication manager** | Leggere una sintesi esecutiva, grafici pronti, indici confrontabili nel tempo |
| **Supervisore RepTech** (ente regolatore) | Indicatori standardizzati sulla reputazione digitale dei soggetti vigilati, file di interscambio, registro di sicurezza |
| **Data scientist** | API, export, golden set annotati, fonti automatiche (RSS, GDELT) |

## 4. Obiettivi e metriche di successo

| Obiettivo | Metrica | Stato |
|---|---|---|
| Import universale (CSV, XLSX, JSON, NDJSON, download BW grezzi) | Formati reali testati importati; batch 10×22 MB in < 25 s | Fatto (19,4 s misurati) |
| Dashboard veloce | Seconda apertura < 0,1 s; primo paint < 2 s a cache calda | Fatto (~0,07 s su 77k mention) |
| Insight AI | Sintesi ancorate ai dati, non promozionali | Fatto |
| Multi-tenancy e accesso sicuro | Zero fughe di dati tra organizzazioni nei test di isolamento | Fatto |
| Modulo RepTech | Copertura dei requisiti del capitolato G001/26 | Fatto (MVP) |
| Export per il board | File generati su dataset > 50k righe | Fatto |
| Billing per organizzazione (M5.3) | Primo addebito a un cliente reale | Da fare |

## 5. Funzionalità principali

1. **Import guidato**: drag-and-drop, riconoscimento formato, wizard di mappatura con valori d'esempio e livello di confidenza; in alternativa scarico diretto dalle API Brandwatch (token personale, query e periodo).
2. **Dashboard**: KPI, volume e picchi, sentiment nel tempo, canali, influencer, domini, tipo media, word cloud, entità (#hashtag, @menzioni).
3. **Temi**: tassonomia generata da LLM, grafo delle connessioni tra temi, sottotemi.
4. **Insight AI**: insight per progetto (mostrato nella Dashboard come "Sintesi per il management" e ripreso nel Report e nelle slide: una sola chiamata), "chiedi ai dati", sentiment mancante calcolato da LLM.
5. **Brand tracciati**: filtro globale per brand e confronto deterministico (share of voice).
6. **Report**: CSV, XLSX, PPTX.
7. **RepTech**: enti vigilati, social e interlocuzioni, news, comparativa, vista annuale, monitoraggio modelli, interscambio flussi, registro di sicurezza, conservazione dati.

## 6. Modello di business

- **Fase 1, interno:** uso in EY sui progetti di reputation e social listening.
- **Fase 2, vendita esterna:** SaaS multi-tenant. Prezzo per numero di mention elaborate al mese e numero di utenti per organizzazione.
- **RepTech:** licenza dedicata per enti regolatori.

## 7. Fuori perimetro

- Scraping proprietario delle piattaforme social (vincoli di termini d'uso e GDPR).
- Connettori in streaming in tempo reale.
- App mobile nativa.
- Integrazioni CRM/ERP.
- Traduzione automatica dei contenuti.

## 8. Rischi e dipendenze

| Rischio | Mitigazione |
|---|---|
| Costi LLM variabili | Feature AI lazy (on-demand), cache, scelta del modello per organizzazione |
| Dati reali incompleti (reach/engagement spesso a 0 negli export) | Uso delle interazioni e dei follower come proxy; pannelli nascosti sotto il 15% di copertura; l'indice di Visibilità ridistribuisce il peso della reach quando copre meno del 15% dei post. Dalle API Brandwatch reach, follower e interazioni arrivano (fix del 2026-10-24) |
| Profilo legale delle fonti dati | Solo export forniti dall'utente e fonti conformi (RSS, GDELT); decisione sulla sezione "Fonti" ancora aperta |
| Billing assente | Milestone M5.3, unico blocco alla vendita esterna |

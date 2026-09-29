# RepTech MVP — design

Data: 2026-09-24 · Branch: `claude/relaxed-mendel-1myn3z` (PR vincenzom1986/research-insight#1)

## Contesto e obiettivo

Gara Banca d'Italia G001/26: la soluzione SaaS deve **esistere ed essere identificabile già alla
presentazione dell'offerta** (Chiarimenti n.2, R5). research-insight è una piattaforma di listening
generica; questo MVP la trasforma in **RepTech dimostrabile**: enti vigilati, interlocuzioni con
tempi di risposta, sentiment a 5 classi, topic col Dizionario Tematico e tutte le sezioni della
dashboard del capitolato (§4.5), più l'area Supervisor (monitoraggio modelli, interscambio flussi).

Si appoggia alla spec del motore AI (`2026-09-24-reptech-motore-ai-rdi-design.md`) e al pacchetto
`ml/reptech_ml` (S1–4).

## Decisioni (brainstorming)

1. **Modulo nello stesso repo**: stesso backend/frontend; research-insight resta intatto.
2. **Un workspace per org, ente = dimensione**: `projects.kind = 'reptech'`, tabelle
   `supervised_entity` + `mention_entity` sul pattern `mention_brand`/`mention_theme`.
3. **Interlocuzioni MVP = rilevamento + prima risposta** (metadati di thread, altrimenti euristica),
   tempi di risposta, reiterazioni a 7 giorni. Passaggio in privato e risoluzione → 2ª fase.
4. **Tutte le sezioni della dashboard** nell'MVP, vista annuale inclusa (statistiche d'esempio
   finché la Banca non fornisce le proprie).
5. **Dati**: import file esistente + interfaccia `Source` con un primo connettore conforme.
6. **Ordine: fette verticali** in 4 ondate, ognuna dimostrabile.
7. **Topic modelling non supervisionato su worker ML separato** (`ml-worker`, CPU, torch/BERTopic).

## Fuori dall'MVP

SAML 2.0, MFT (HTTPS X.509 / SFTP), report PDF e report tematici/periodici, audit WCAG AA/JAWS
completo, passaggio in privato e risoluzione delle interlocuzioni, SLA/help desk, connettori
licenziati (social e news DB con testo integrale).

## 1. Architettura e modello dati

- **`projects.kind`** (`listening` default | `reptech`), migrazione additiva. Il frontend mostra le
  sezioni RepTech solo per `reptech`.
- **Ruoli**: RepTech User = `member`; RepTech Supervisor = `admin`/`owner` (`require_role("admin")`).
  SAML/file ruoli MFT mapperanno sugli stessi ruoli.
- **Codice condiviso**: i moduli puri di `ml/reptech_ml` (labels, dictionaries, entities, topic a
  regole, prompt+parser del labeler LLM) si spostano in **`backend/app/reptech/core/`**; `ml/` li
  re-esporta (shim) → produzione e RDI usano lo stesso codice. Dipendenza sempre ml → backend.
- **Tabelle nuove** (tutte in `delete_project_cascade`):

| Tabella | Contenuto |
|---|---|
| `dictionary_upload` | kind (`enti`/`tematico`), filename, contenuto, note ≤200, user_id, uploaded_at, `effective_from` (1° del mese), stato validazione + errori, deleted_at |
| `supervised_entity` | upload_id, entity_key, name, vat, abi, category, accounts (JSON), keywords (JSON) |
| `entity_stats` | project_id, entity_key, year, reclami, esposti, ricorsi_abf, rapporti, finanziamenti, raccolta |
| `mention_entity` | mention_id, entity_key, kind (explicit/implicit), is_target, upload_id |
| `mention_enrichment` | mention_id (PK), source_type (post/news), author_role (utente/ente), is_private_user, sentiment_class, sentiment_score, lang, is_interlocution, topic_primary, topics (JSON), topic_evidence, model_versions (JSON), enriched_at |
| `interlocution` | project_id, mention_id, entity_key, kind, opened_at, response_mention_id, response_at, response_minutes, match_method (metadata/heuristic/none), reiteration_of |

- **Ingest**: nuovi campi canonici `parent_external_id`, `thread_id`, `title` (+ alias BW/Sprinklr).
  Repost = `shares` (alias già copre retweet/repost).

## 2. Arricchimento

- **Dizionari**: validazione immediata; `effective_from` = 1° del mese successivo se caricato entro
  il giorno 10, altrimenti del mese seguente (RF-WEB-INTER-OBB-004); cestino solo entro il 10 e solo
  per upload non ancora in vigore. Ogni mention usa la versione **in vigore alla sua data di
  pubblicazione**. Azione "Applica subito" solo-demo (Supervisor), marcata come tale.
- **Enti e autore**: `EntityMatcher` (esplicita @handle / implicita), target = prima esplicita o
  prima implicita; `author_role = ente` se l'handle è un account del dizionario; utente privato =
  non ente e non fonte news (raffinamento successivo).
- **Interlocuzioni**: candidato = post di utente verso un ente; interlocuzione se il classificatore
  dice "problema verso l'ente"; risposta = post dell'account dell'ente con `parent_external_id`/
  `thread_id` che punta al post (metadati), altrimenti post dell'ente sullo stesso canale che
  menziona `@utente` entro 7 giorni (euristica, il più vicino); `response_minutes`; reiterazione =
  stesso utente pseudonimizzato → stesso ente entro 7 giorni dalla precedente (stesso topic primario
  come proxy di "stesso argomento").
- **Sentiment/topic**: router per task (backend `llm` con prompt/parser delle linee guida finché il
  modello addestrato non c'è; topic con dizionario a regole + evidenze; topic generali BERTopic sul
  worker). Versione del modello salvata per riga.
- **Filtri news**: corpo/titolo < 3 caratteri, duplicati, rubriche, rassegne/quotazioni.
- **Job** per progetto (pattern `app/api/sentiment.py`): enti → sentiment/topic/interlocuzione →
  abbinamento risposte/reiterazioni; lanciato dopo il confirm di ingest (progetti reptech) e ai cambi
  di dizionario; clear cache a fine job.

## 3. API e interfaccia

Filtri comuni: periodo (mese|anno), ente o categoria, topic, classe/score sentiment, fonte, lingua
(vista annuale: solo anno, niente topic/sentiment). Somme per quantità, medie per gli score.

Endpoint `/projects/{id}/reptech/…`: `home`, `social`, `news`, `comparison`, `annual`, `entities`,
`entities/{key}`, `mentions`, `interchange/*`, `playground/*` (dettaglio requisiti coperti nella
tabella del brainstorming: HOME-001…005, SOC-001…010, NEWS-001…005, COMP-001, VIS-001…004,
GEN-001…003, INTER-001…004, MON-001/003, RETR-001). Cache pannelli esistente.

Frontend: `components/reptech/` con i primitivi esistenti (Card, Recharts, `InfoHint`,
`RankedBarList`), tooltip sui valori, tutto in italiano.

## 4. Ondate

| Ondata | Contenuto | Dimostra |
|---|---|---|
| 1 | kind, core condiviso, tabelle, Dizionario Enti (upload minimo), campi ingest, job arricchimento (enti, sentiment 5 classi, topic dizionario, interlocuzioni + prima risposta), filtri, Home, Social, Enti + scheda, lettura post | enti, esplicite/implicite, interlocuzioni con tempi di risposta, sentiment/topic |
| 2 | filtri news, News (keyword → titoli, lettura articolo), Comparativa, `ml-worker` + BERTopic | quadro social + news |
| 3 | Interscambio completo (regola del 10, log, cestino, download indicatori), Monitoraggio (playground singolo/batch, versioni, bias), ruoli | area Supervisor |
| 4 | Vista annuale (100k rapporti, mediane, ottili, 3 anni), `Source` + connettore RSS/GDELT | copertura sezioni + raccolta continua |

Criteri per ogni ondata: test SQLite **e** Postgres verdi; smoke su dataset reale di banche;
research-insight (`kind=listening`) invariato; tempi dashboard entro 5 s (filtri standard) / 10 s
(personalizzati) grazie a cache e warmer.

## Rischi

- **Metadati di thread** assenti in alcuni export → più peso all'euristica, esplicitato nel
  `match_method` (spiegabilità) e da misurare sul dataset reale.
- **Costo LLM** del backend `llm` su volumi grandi: batch, cache per testo, solo righe nuove;
  sostituito dal modello addestrato appena disponibile.
- **Scala**: 400–700 enti × volumi reali → matching regex ~5,5 s/10k testi: accettabile per il job
  offline dell'MVP; Aho-Corasick se necessario.

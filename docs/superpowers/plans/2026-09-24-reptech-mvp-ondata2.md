# RepTech MVP — piano ondata 2 (News, Comparativa, topic generali)

Spec: `docs/superpowers/specs/2026-09-24-reptech-mvp-design.md` §4 (ondata 2). Branch
`claude/relaxed-mendel-1myn3z`, PR vincenzom1986/research-insight#1.

Obiettivo: quadro social + news dimostrabile. Requisiti coperti: RF-NEWS-OBB-002 (esclusioni),
-003 (ambiti rilevanti: topic generali non supervisionati + ambiti di tutela dal Dizionario
Tematico), -004/-005 (sentiment e dimensioni per articolo, già in ondata 1), -006 (indicatori),
RF-NEWS-QUAN-002 (anomalie, migliorativo), RF-SOCIAL-OBB-002 (esclusione sponsorizzati),
RF-WEB-DASH-NEWS-OBB-001…005, RF-WEB-DASH-COMP-OBB-001, RF-WEB-DASH-HOME-OBB-005
(approfondimento topic).

Terminologia: **ambiti di tutela** = topic del Dizionario Tematico (regole + evidenze);
**topic generali** = cluster BERTopic non supervisionati (worker ML).

## Task

1. **Esclusioni (stadio A2)** — `reptech/core/sources.py`: `exclusion_reason(source_type, title,
   text, n_entities)` pura → `sponsor` (post), `empty_body`/`short_title`/`roundup`/`multi_entity`
   (news). `reptech/exclusions.py`: `run_exclusions` (keyset) + duplicati news
   (titolo+corpo normalizzati, resta il più vecchio). Colonna `mention_enrichment.excluded_reason`.
   Esclusi: niente classificazione LLM, fuori da tutti gli aggregati e dai contenuti.
2. **Topic generali (worker ML)** — tabelle `topic_model_run` (coda: queued/running/done/failed,
   scope, parametri, versione, n_docs, errore) e `general_topic` (run, scope, topic_id, label,
   keywords, size); colonna `mention_enrichment.topic_general`. `reptech/topic_model.py`:
   `TopicModeler` protocol, `BERTopicModeler` (import pigro; embedding sentence-transformers o
   `tfidf` offline), `FakeTopicModeler`; `enqueue_run`, `claim_next_run` (skip locked su PG),
   `process_run` (testi mascherati verso l'ente, per scope news/post, assegna i cluster; l'ultima
   run riuscita è quella attiva). `app/reptech/worker.py` = loop `python -m app.reptech.worker`.
   `backend/requirements-ml.txt` + `backend/Dockerfile.ml` + servizio compose `ml-worker` sotto
   profilo `ml` (non parte di default). Coda riempita a fine pipeline e da endpoint Supervisor.
3. **Aggregati** — `reptech/analytics.py`: `news(rows, …)` (totali, articoli su tematiche di
   tutela, score medio tutela, ripartizioni per ambito/topic generale/sentiment con %, mensili per
   sentiment e per ambito, parole chiave per ambito, anomalie), `detect_anomalies` pura (crescita
   repentina articoli di tutela per ente, transizione del sentiment verso il negativo),
   `comparison(rows)` (mensile post vs articoli, classi di sentiment per fonte con volumi per
   canale, score medio mensile), `topic_detail(rows, topic)` (enti sul topic, andamento, parole
   chiave). `fetch_rows` esclude `excluded_reason`, porta `topic_evidence`/`topic_general`.
4. **API** — `GET reptech/news`, `reptech/comparison`, `reptech/topics/{id}`,
   `GET/POST reptech/topic-model` (stato ultima run / accoda: Supervisor). `mentions`:
   `order=date|sentiment`, `keyword=`, `general_topic=`.
5. **Frontend** — sidebar News/Comparativa; `ReptechNews` (KPI, sentiment, ambiti → parole chiave
   → titoli per score, mensili, topic generali con stato del modello, anomalie, titoli per
   sentiment + lettura), `ReptechComparison`, `TopicDetail` dalla Home.
6. **Demo e smoke** — dataset sintetico con articoli da escludere e duplicati; smoke Postgres con
   worker reale (BERTopic, embedding `tfidf` perché l'ambiente non raggiunge huggingface.co).

Criteri: test SQLite e Postgres verdi, `kind=listening` invariato, nuove tabelle in
`delete_project_cascade`, migrazione su DB vergine, smoke con dati realistici.

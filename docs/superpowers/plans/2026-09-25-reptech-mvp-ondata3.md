# RepTech MVP — piano ondata 3 (area Supervisor: Monitoraggio modelli + Interscambio flussi)

Spec: `docs/superpowers/specs/2026-09-24-reptech-mvp-design.md` §4 (ondata 3). Branch
`claude/relaxed-mendel-1myn3z`, PR vincenzom1986/research-insight#1.

Requisiti coperti: RF-IA-MON-OBB-001 (playground singolo + batch Excel), -002/-004 (metriche su
dataset di test con golden), -003 (bias per sostituzione dell'ente target), RF-IA-RETR-OBB-001
(scelta del modello nei risultati e nel playground), RF-IA-MOD-OBB-002 (aggiornamento modelli:
riclassificazione e attivazione di una nuova versione), RF-IA-MOD-QUAL-001 (spiegabilità:
testo mascherato, parole chiave, motivazione), RF-WEB-RUO-OBB-001/002 (sezioni visibili solo al
Supervisor), RF-WEB-INTER-OBB-001…004 (upload dizionari con log/cestino, download dei file degli
indicatori social e news del mese).

## Task

1. **Metriche nel core** — `ml/reptech_ml/eval/{metrics,points,text}` → `backend/app/reptech/core/`
   (alias in `ml/` come per gli altri moduli): produzione e RDI calcolano con lo stesso codice.
2. **Registro modelli** — tabelle `reptech_model` (versione, backend llm/lexicon, parametri,
   attivo) e `mention_prediction` (risultati per mention e per modello). `run_classification`
   registra il modello e scrive la predizione; la pipeline usa il modello ATTIVO del progetto
   (default org risolto a un id concreto, niente "default" ambiguo). Job "Classifica con un
   modello" (predizioni senza toccare la dashboard) e "Attiva modello" (copia nelle righe
   arricchite + ricalcolo topic e interlocuzioni). Recupero pigro dello storico (righe già
   classificate prima del registro).
3. **Scelta del modello nei risultati (RETR-001)** — filtro `model` nella barra filtri: le sezioni
   leggono sentiment e interlocuzione dal modello scelto (`fetch_rows` in join con
   `mention_prediction`); l'abbinamento delle risposte resta quello del modello attivo.
4. **Playground** — singola istanza (testo, tipo di analisi, account/ente target, modello) con
   spiegazione (ente riconosciuto, testo mascherato, parole chiave, motivazione, topic generale
   più affine); batch Excel (prima colonna testo, colonne opzionali ente/fonte) → stesso file
   con le colonne dei risultati.
5. **Valutazione** — Excel con testo + golden (sentiment, topic) → precision/recall sui negativi,
   macro-F1, misclassification/unclassified rate, punti RDI; foglio risultati + foglio metriche.
   Coherence/diversity dei topic generali calcolate dal worker a fine run e mostrate per run.
6. **Bias** — sostituzione del nome dell'ente target con altri enti del dizionario, con e senza
   mascheramento: variazione di score e cambi di classe per ente sostituto.
7. **Interscambio** — sezione solo Supervisor: upload (dizionari, già in ondata 1, spostato qui) e
   download dei file indicatori per mese (social e news, Excel con legenda + CSV), un riga per
   ente + riga di sistema, con versioni dei modelli e data di produzione.
8. **Frontend + ruoli + smoke** — sezioni "Monitoraggio modelli" e "Interscambio flussi" solo per
   Supervisor (backend `require_role("admin")`), selettore modello nella barra filtri, smoke
   Postgres con dati dimostrativi.

Criteri: test SQLite e Postgres verdi, `kind=listening` invariato, nuove tabelle in
`delete_project_cascade` (+ `mention_prediction` in `delete_dataset_cascade`), migrazione su DB
vergine, smoke con dati realistici.

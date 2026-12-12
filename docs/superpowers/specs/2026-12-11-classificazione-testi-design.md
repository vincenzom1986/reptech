# Classificazione testi — giro in 4 passi con revisione dei casi incerti

Data: 2026-12-11 · Stato: approvato il layout (anteprima a 4 schermate), specifica da rivedere.

## Obiettivo

La sezione «Valutazione su dataset» diventa **Classificazione testi**, una funzionalità dell'applicativo:
si carica un training etichettato, un test e una tassonomia; l'app esegue i tre task (sentiment,
topic multi-label, topic modeling); una persona **rivede i casi incerti dopo l'elaborazione**,
con gli elementi per valutare; si consegnano i CSV e la documentazione metodologica.

Vincoli:
- La correzione avviene **solo dopo** l'elaborazione completa e **solo** sugli output del test.
- Ogni correzione conserva l'output originale del modello e finisce nel registro della metodologia.
- Si può sempre scaricare anche la versione «solo modello».
- Il giorno della prova (17/12) tutto il percorso deve stare in un'ora: la revisione è facoltativa
  e mai bloccante (i casi non rivisti restano come deciso dal modello).

## Informazione e navigazione

- Voce di menu **Classificazione testi** (al posto di «Valutazione su dataset»), visibile come oggi
  ad admin/owner. L'id interno della sezione (`rt-rdi`) resta, cambia solo l'etichetta.
- Pagina di arrivo: elenco dei giri (stato, data, file, punteggio golden se presente) con
  «Nuovo giro». La scheda «Configurazione» sparisce (la configurazione è in Impostazioni › Modelli AI
  e, per il singolo giro, nel passo 1). «Prova generale» diventa il riquadro «Kit di prova» nel passo 1.
- Aprendo un giro: intestazione (breadcrumb, nome del giro, riepilogo file e profilo, badge «Dati
  reali», tempo dall'inizio) e stepper **1 Dati → 2 Elaborazione → 3 Revisione → 4 Consegna**.
  Si può tornare a un passo completato; non si salta avanti.
- Barra in basso, fuori dall'area che scorre, **solo pulsanti**: a sinistra l'azione secondaria,
  a destra quella che fa avanzare (Annulla/Avvia elaborazione · Interrompi/Vai alla revisione ·
  Indietro/Vai alla consegna · Indietro/Scarica tutto).

## I quattro passi

### 1. Dati
- Tre riquadri file (training, test, tassonomia) con quanto l'app ha capito: righe, colonne,
  distribuzione, gerarchia della tassonomia; «Sostituisci file».
- Anteprima delle prime 6 righe del training con le colonne riconosciute (testo, sentiment, topic,
  separatore). Se il riconoscimento fallisce: scelta delle colonne con menu a tendina (riusa
  `train_columns`/`test_columns` di `RunConfig`).
- Colonna destra: configurazione del giro (dal profilo attivo, modificabile per il solo giro),
  «Dati reali» con l'avviso di residenza già esistente, distribuzione di sentiment e topic nel training,
  «Kit di prova» (carica i file di un kit e il golden).
- Il giro viene creato solo con «Avvia elaborazione» (nessuna bozza salvata sul server).

### 2. Elaborazione
- Una riga per task con fase corrente, percentuale e dettaglio (chiamate LLM, errori, casi incerti).
- Tre indicatori: tempo trascorso con stima residua, chiamate LLM con errori e tempo medio,
  casi incerti trovati finora. Registro a destra (il `progress.log` già esistente).
- «Vai alla revisione» attivo a giro `done`; con `failed` la pagina mostra l'errore e «Riprova».

### 3. Revisione
- Tre schede (Sentiment, Topic, Topic modeling) con contatore «rivisti / da rivedere».
- Colonna sinistra: elenco dei casi incerti ordinati per incertezza decrescente, filtri «Da rivedere»,
  «Disaccordo» (modello locale ≠ LLM), «Rivisti».
- Centro: il post e gli elementi per valutare (vedi sotto), poi la decisione.
- Tastiera: sentiment `1/2/3`; topic `spazio` per attivare/disattivare il topic evidenziato, frecce per
  muoversi; topic modeling scelta del topic o `-1`. `Invio` conferma e passa al successivo, `S` salta.
  Motivazione facoltativa (va nel registro). Ogni decisione si salva subito (nessun «Salva»).
- Confermare la scelta del modello conta come «rivisto» ma non come correzione.

### 4. Consegna
- Quanti casi rivisti e corretti per task; registro delle correzioni (post, task, output del modello,
  correzione, motivazione, autore, ora) con link «Torna alla revisione».
- Controlli di formato (§7) eseguiti sui file **con** le correzioni.
- Scelta «Con correzioni» / «Solo modello»; download dei tre CSV, della metodologia (PDF) e dello zip.

## Casi incerti ed elementi per valutare

Calcolati dal worker durante il giro e salvati con il giro (oggi probabilità e accordi vengono
calcolati e poi scartati).

**Sentiment** — incerto se il margine fra le prime due classi è sotto `review_margin`
(predefinito 0,15) oppure se modello locale e LLM sono in disaccordo. Elementi:
probabilità delle tre classi (quelle usate per la decisione finale), verdetto del modello locale con
la sua probabilità, verdetto dell'LLM, motivazione dell'LLM (vedi sotto), 3 post del training più simili
(similarità coseno sugli embedding già calcolati) con la loro etichetta.

**Topic** — per ogni post si guardano solo le due decisioni più fragili del motore locale: il topic
scelto più debole (minimo di probabilità − soglia fra i scelti) e l'escluso più forte (massimo fra gli
esclusi). La banda è relativa alla soglia: il post è in bilico se per una delle due |p − t| / max(t; 0,05)
non supera `review_band` (predefinito 15%, cioè ±0,03 con soglia 0,20; sul set di sviluppo realistico
segna circa 170 post su 600 compresi i 50 senza topic); è incerto anche se locale e LLM divergono su
almeno un topic o se resta senza topic. Elementi: per ogni topic candidato probabilità e soglia, con le
due decisioni in evidenza (segnate «in bilico» se entro la banda), quali topic ha scelto l'LLM, i topic
ereditati dal padre (`parent_is_a`), 3 post simili del training con i loro topic.

**Topic modeling** — incerti gli outlier (`-1`) e i post con appartenenza debole: similarità coseno
al centroide del proprio topic sotto `review_tm_sim` (predefinito 0,3; si usa la similarità e non la
probabilità di BERTopic perché quest'ultima non viene calcolata, per non rallentare il giro). Elementi: topic assegnato e le sue 10 parole chiave, i 2 topic più
vicini con similarità e parole chiave, 3 post rappresentativi del topic proposto.

**Motivazione dell'LLM** — non si chiede nelle chiamate principali (costerebbe tempo su 600 post).
A fine giro, se l'LLM è attivo, una seconda passata chiede una motivazione breve (max 30 parole)
solo per i casi incerti di sentiment e topic, a lotti e con lo stesso limite di parallelismo; se
fallisce o l'LLM è spento, la motivazione manca e la pagina lo dice. Tempo massimo della passata:
`review_rationale_timeout` (predefinito 60 s), oltre il quale si chiude senza le motivazioni restanti.

Le soglie sono parametri nuovi dello schema RDI (gruppo «Revisione»), quindi modificabili da Modelli AI.

## Dati e API

- Nuova colonna `rdi_run.review` (JSON): per task l'elenco dei casi incerti con `post_id`, `text`,
  `model` (output del modello), `evidence` (struttura per task, come sopra), `uncertainty` (0–1,
  per l'ordinamento), `disagreement` (bool). Dimensione attesa: ≤ 200 casi × pochi KB.
- Nuova tabella `rdi_correction`: `id`, `run_id` (FK, cascade), `task`, `post_id`, `value` (JSON,
  la decisione), `confirmed_model` (bool: confermato senza modifiche), `note`, `user`, `created_at`,
  vincolo unico (`run_id`, `task`, `post_id`): l'ultima decisione sostituisce la precedente.
- Il worker salva anche gli output completi del modello per tutti i 600 post
  (`rdi_run.predictions`, JSON) così da rigenerare i CSV con le correzioni senza rieseguire il giro.
- API (prefisso `/rdi/runs/{id}`):
  - `GET /review?task=` → casi incerti con eventuale correzione;
  - `PUT /review/{task}/{post_id}` → salva la decisione (`value`, `note`); 409 se il giro non è `done`;
  - `DELETE /review/{task}/{post_id}` → ripristina l'output del modello;
  - `GET /corrections` → registro;
  - `GET /download?version=corrected|model&file=` → CSV, metodologia o zip, generati al volo da
    `predictions` + correzioni, con i controlli §7 ricalcolati.
- Eventi nel registro di audit: `rdi.review` (decisione) con run, task, post.

## Metodologia

Nuova sezione «Revisione umana»: numero di casi incerti per task e criterio usato, quanti rivisti e
quanti corretti, tabella delle correzioni con l'output originale del modello, avvertenza che i casi
non rivisti sono rimasti come deciso dal modello. Nella versione «Solo modello» la sezione dice che non
ci sono correzioni.

## Errori e casi limite

- Giro vecchio senza `review`/`predictions`: la Revisione mostra «Giro eseguito prima della revisione:
  rilancialo per rivedere i casi incerti»; la Consegna offre solo i file originali.
- Correzione su un post inesistente o con valore non valido (sentiment fuori dalle classi, più di 5
  topic, topic non in tassonomia, id di topic modeling inesistente) → 422 con messaggio.
- Due persone sullo stesso giro: vince l'ultima decisione; la lista si ricarica a ogni conferma.
- Giro eliminato: correzioni eliminate in cascata.

## Test

- Backend: calcolo dei casi incerti per task su dati sintetici (margine, banda di soglia, outlier);
  vicini più simili; salvataggio/sostituzione/ripristino di una correzione; validazione dei valori;
  rigenerazione dei CSV con correzioni (controlli §7 superati, propagazione `parent_is_a` applicata
  anche ai topic corretti); metodologia con e senza correzioni; giro vecchio senza `review`.
- Passata delle motivazioni con LLM finto: lotti, timeout, LLM spento.
- Frontend (vitest senza jsdom, come oggi): rendering dei quattro passi con dati iniettati, stepper,
  scorciatoie (funzione pura che mappa tasto → azione), contatori, scelta della versione da scaricare.
- Prova completa sul set di sviluppo realistico (`~/reptech-rdi-dev/dev1`) in locale, poi su Azure.

## Fuori ambito

- Coda di revisione trasversale a più giri.
- Correzioni sul training o ri-addestramento con le correzioni.
- Più revisori con assegnazione dei casi.

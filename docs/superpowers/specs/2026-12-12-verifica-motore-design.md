# Verifica del motore rispetto ai requisiti — progetto

Data: 2026-12-12. Ramo di lavoro: `feat/verifica-motore`, a partire da `feat/rdi-prova`.

## Scopo

Dimostrare, requisito per requisito, che il motore RepTech calcola ciò che i requisiti funzionali
chiedono: individuazione dei contenuti, interlocuzioni, risposte, reiterazioni, esiti, indicatori,
aggregazioni e vista annuale. Dove non lo fa, correggerlo.

Il testo letterale dei requisiti e l'elenco delle interpretazioni restano fuori dal repository.
Qui entrano solo i codici dei requisiti, le prove e il codice.

## Perimetro

Tre consegne, nello stesso schema, in quest'ordine.

| Consegna | Requisiti | Moduli |
|---|---|---|
| 1. Social | RF-SOCIAL-OBB-002…015, RF-WEB-DASH-SOC-OBB-009 | `enrich`, `exclusions`, `interlocutions`, `core/outcome`, parte social di `analytics`, `indicators` |
| 2. News | RF-NEWS-OBB-002…006 | `exclusions` (articoli), parte news di `analytics`, `indicators` |
| 3. Aggregazioni e vista annuale | RF-WEB-DASH-GEN-OBB-002, RF-WEB-DASH-VIS-OBB-001…004 | `analytics` (aggregazioni per periodo ed ente), `annual` |

Fuori perimetro:

- la qualità dei modelli (riconoscimento di interlocuzioni, sentiment, argomenti): qui si verificano
  regole e conti a valle di etichette date;
- le fonti dati, la spiegabilità e i ritocchi di dashboard, salvo l'aggiunta descritta in
  «Correzione già decisa».

## Regola sulle differenze

- Testo chiaro e codice diverso: è un errore. Si corregge e si riporta nel resoconto di consegna.
- Testo ambiguo o silente: il lavoro si ferma. L'ambiguità diventa una domanda al responsabile del
  prodotto, una per volta, con le letture possibili, pro e contro di ciascuna e il grado di aderenza
  al requisito. La decisione va nell'elenco delle interpretazioni (fuori dal repository).

## I cinque passi di ogni consegna

1. **Lettura a fronte.** Confronto tra codice e testo, requisito per requisito. Produce l'elenco
   degli errori chiari e l'elenco delle ambiguità.
2. **Domande.** Tutte le ambiguità vengono decise prima di scrivere prove o correzioni.
3. **Scenari.** Per ogni requisito, casi piccoli con risultato atteso scritto a mano dal testo e
   dalle decisioni prese. Si scrivono prima delle correzioni: quelli che falliscono mostrano l'errore.
4. **Ricalcolo indipendente.** Un secondo calcolo degli indicatori applicato ai dati dimostrativi
   (`demo/snapshot`, `ml/reptech_ml/demo_seed.py`) e confrontato con dashboard, file degli indicatori
   e vista annuale. Una differenza che non è un errore chiaro torna al passo 2.
5. **Correzioni e tabella.** Correzione, nuova esecuzione di tutte le prove, tabella di
   tracciabilità.

## Prove di conformità

Cartella nuova `backend/tests/conformita/`. Le prove per modulo già presenti restano invariate.

| File | Contenuto |
|---|---|
| `test_rf_social_002.py` … `test_rf_social_015.py` | scenari, un requisito per file |
| `test_rf_dash_soc_009.py` | quote di risposta ed esito, tempi medi |
| `test_rf_news_002.py` … `test_rf_news_006.py` | scenari news |
| `test_rf_dash_gen_002.py` | somme per le quantità, medie per gli score |
| `test_rf_dash_vis_001.py` … `test_rf_dash_vis_004.py` | vista annuale |
| `scenari.py` | costruttori di casi (utente, ente, post, risposta, distanza in giorni), basati su `tests/reptech_helpers.py` |
| `ricalcolo.py` | secondo calcolo degli indicatori |
| `test_ricalcolo_demo.py` | confronto tra ricalcolo e motore sui dati dimostrativi |

Ogni prova porta un marcatore pytest `requisito("<codice>")` e una frase che dice cosa verifica.

Gli scenari insistono sui confini: 7 giorni esatti e 7 giorni più un minuto; catene di tre
reiterazioni; due risposte dell'ente alla stessa interlocuzione; risposta precedente al post;
utente senza nome; ente senza rapporti nella vista annuale; numero di enti non divisibile per otto
negli ottili.

## Ricalcolo indipendente

Vincoli che lo rendono indipendente:

- nessuna importazione da `analytics`, `indicators`, `annual`, `interlocutions`;
- lettura delle righe grezze dal database (contenuti, etichette, tabella delle interlocuzioni);
- calcolo con cicli semplici, senza ottimizzazioni;
- per la catena social, ricostruzione autonoma di risposte e reiterazioni a partire dai post, poi
  confronto con la tabella prodotta dal motore;
- mediane e ottili con la libreria standard di Python.

Il confronto copre ogni ente, la riga di sistema e ogni mese dei dati dimostrativi, sulle tre
uscite: dashboard, file degli indicatori, vista annuale. In caso di differenza la prova riporta
ente, mese, indicatore e i due valori.

Limite: il ricalcolo è scritto dalla stessa mano che ha letto il motore. Riduce il rischio di errore
comune e non lo elimina; per questo i risultati attesi degli scenari sono scritti a mano.

## Tabella di tracciabilità

Un comando (`python -m tests.conformita.tracciabilita`, da `backend/`) legge i marcatori e l'esito
delle prove e produce: requisito, numero di prove, superate, fallite, requisiti senza prove. Nel
repository entra il comando. La tabella corredata dei riferimenti al testo resta fuori.

## Correzione già decisa: doppia reiterazione

Decisione del 2026-12-12.

- **Regola.** Un'interlocuzione è una reiterazione se lo stesso utente si rivolge allo stesso ente
  entro 7 giorni dall'invio precedente; ogni reiterazione punta alla precedente (catena).
  L'argomento non entra nella regola. Su ogni legame si registra se l'argomento principale coincide.
- **Dati.** Tabella `interlocution`: nuova colonna booleana `reiteration_same_topic`, con migrazione
  Alembic (successiva a `e1f2a3b4c5d6`).
- **Esito.** In `detect_outcomes` la reiterazione vale come segnale negativo solo se è sullo stesso
  argomento.
- **Indicatori.** `analytics.social`: `reiterations` e `reiterations_pct` seguono la regola nuova;
  nuovo `reiterations_same_topic`. `indicators`: descrizione di `reiterazioni` corretta e nuova
  colonna `reiterazioni_stesso_argomento`.
- **Dashboard.** In Social, accanto alle reiterazioni, «di cui sullo stesso argomento». Guida in
  linea aggiornata.
- **Dati esistenti.** Dopo il rilascio le interlocuzioni di ogni progetto vanno ricostruite
  (`run_interlocutions`, ripetibile). I file degli indicatori dei mesi passati, se riprodotti,
  riportano reiterazioni più alte: va scritto in `docs/reptech/servizio.md`.

## Regole per le correzioni

- Prima lo scenario che fallisce, poi la correzione.
- Ogni correzione che cambia un numero visibile (dashboard o file) va nel resoconto, anche se è un
  errore chiaro.
- Una modifica alla struttura dei dati oltre la colonna sopra richiede conferma preventiva.
- Nessun rilascio, nessun invio al server, nessuna unione su `main` senza conferma esplicita.

## Criteri di chiusura di una consegna

1. Ogni requisito della consegna ha almeno uno scenario e tutti gli scenari passano.
2. Il ricalcolo coincide con il motore su tutti gli enti e i mesi dei dati dimostrativi; ogni
   differenza residua è una voce decisa dell'elenco delle interpretazioni.
3. Le prove complete di backend e frontend passano.
4. Sono consegnati: tabella di tracciabilità, elenco degli errori corretti con prima e dopo, elenco
   delle interpretazioni aggiornato.

## Ciò che questo lavoro non dimostra

La correttezza su dati reali. I dati dimostrativi sono generati; i casi propri di un flusso vero
(formati dei metadati di risposta, stesso nome utente su canali diversi) si vedranno solo con le
fonti reali.

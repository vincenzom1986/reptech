# Contenuto che nomina più enti (progetto I4 + I16) — progetto

Ramo `feat/post-piu-enti`, sopra `feat/verifica-motore`. Decisioni dell'utente: I4 (2026-12-12,
compreso il cambio della struttura dei dati), I16 (estensione alle news), I23 (coppie da valutare
nascoste fino al ricalcolo), I24 (post degli enti solo sull'ente autore). Requisiti toccati:
RF-SOCIAL-OBB-003…006, 010…012, 014, RF-NEWS-OBB-002/006, RF-WEB-DASH-*. L'utente decide se il ramo
entra nella prova del 17 dopo aver visto i numeri.

## Obiettivo

Oggi un contenuto (post o articolo) ha un solo ente destinatario: il primo citato con account,
altrimenti il primo nominato. Gli altri enti nominati non ricevono quel contenuto. Dopo il cambio
**l'unità di valutazione è la coppia contenuto + ente**: ogni ente nominato in un contenuto di un
utente ha il proprio giudizio, score, argomenti, tono e interlocuzione sì/no. Tutti sono calcolati
sullo stesso testo, con il segnaposto dell'ente spostato sull'ente della coppia.

## Decisioni

| # | Decisione |
|---|---|
| D1 | I campi di valutazione passano sulla riga `mention_entity` (una per coppia). |
| D2 | `mention_enrichment` conserva i dati del contenuto e una **copia** della valutazione dell'ente principale (`target_entity`), così il confronto tra modelli, il campione di riferimento, l'export grezzo e il registro restano invariati. |
| D3 | `interlocution` diventa una per (contenuto, ente): vincolo unico su (`mention_id`, `entity_key`). |
| D4 | Migrazione: la valutazione esistente si copia sulla coppia dell'ente principale; le altre coppie restano «da valutare». |
| D5 (I23) | Una coppia che non è dell'ente principale entra negli indicatori solo quando è valutata (`classified_at` non vuoto). Prima del ricalcolo i numeri restano quelli di oggi. Lo stato del progetto riporta il motivo «valutazioni»: «N valutazioni per ente da fare». |
| D6 (I24) | Solo i contenuti degli **utenti** generano coppie valutate. Un post di un ente resta una riga sola sull'ente autore, senza giudizio; gli enti che nomina non lo ricevono, né nei volumi né nei giudizi. |
| D7 | La vista per ente vede tutte le coppie di quell'ente. |
| D8 | Riga di sistema e totali fra enti: volumi, popolarità (like, condivisioni), utenti distinti e post espliciti/impliciti si contano **per contenuto**, una volta sola, con il tipo di menzione dell'ente principale. Giudizi, score, argomenti, tono e interlocuzioni (con risposte, esiti, tempi e reiterazioni) si contano **per valutazione**, una per coppia. Vale anche per i totali della vista annuale. |
| D9 | Esito di un'interlocuzione verso l'ente X: i collegamenti del post successivo dell'utente restano quelli di oggi (reiterazione, risposta nella discussione, stessa discussione). Il collegamento «stesso ente, stesso canale, stesso argomento» vale se il post **nomina** X (ha una coppia per X, anche non principale), e l'argomento confrontato è quello della coppia. Il segnale del post è il giudizio della coppia (quel post, X) se esiste, altrimenti quello di oggi (giudizio del contenuto o testo). Con un solo ente per testo i numeri non cambiano. |
| D10 | Confronto tra modelli, campione di riferimento (golden), predizioni del registro ed export grezzo restano sull'ente principale (sotto-progetto B). Gli argomenti non supervisionati (`topic_general`) restano per contenuto. |
| D11 | Lettore: un contenuto compare se almeno una delle sue valutazioni corrisponde ai filtri. Mostra una scheda per ente valutato, prima quella dell'ente filtrato (se c'è un filtro), altrimenti quella dell'ente principale. Il totale (`X-Total-Count`) conta i contenuti. |
| D12 | «Utenti verso più enti» conta anche un solo post che nomina due enti. |
| D13 | Una nuova versione del Dizionario Enti può cambiare l'ente principale di un contenuto. Se la coppia del nuovo ente principale ha già una valutazione, si riusa: è copiata sul contenuto senza chiamare il modello. |
| D14 | Attivazione di un altro modello dal registro (`registry.activate`): le predizioni esistono solo per l'ente principale. Si scrivono sulla riga del contenuto **e** sulla coppia principale; le altre coppie tornano «da valutare» (D5: escono dagli indicatori finché non si ricalcola), così nessun indicatore mescola i giudizi di due modelli. |
| D15 | La riclassificazione (con la chiave LLM ha un costo) parte solo da «Ricalcola», che l'utente avvia. Il ramo non la esegue mai da solo. |
| D16 | `RULES_VERSION` non cambia: dopo la migrazione i numeri sono identici a prima. Il bisogno di ricalcolo si segnala con il motivo «valutazioni» (D5). |

## Modello dei dati

`mention_entity`, colonne nuove, tutte annullabili, con lo stesso tipo che hanno su
`mention_enrichment`:
`sentiment_class`, `sentiment_score`, `sentiment_score_method`, `sentiment_rationale`,
`sentiment_refined_from`, `is_interlocution`, `topic_primary`, `topics`, `topic_evidence`, `tone`,
`tone_confidence`, `tone_evidence`, `tone_source`, `model_versions`, `classified_at`.
Indice nuovo: `ix_mention_entity_project_classified` (`project_id`, `classified_at`).

Questi nomi sono la costante `EVAL_FIELDS` (in `app/reptech/pairs.py`, modulo nuovo), usata da
migrazione, classificazione, registro e copia verso il contenuto.

`interlocution`: il vincolo unico su `mention_id` diventa `uq_interlocution_mention_entity`
(`mention_id`, `entity_key`). Con SQLite serve `batch_alter_table`; il nome del vincolo su Postgres
è `interlocution_mention_id_key`.

Migrazione `f8a9b0c1d2e3` (down_revision `e7f8a9b0c1d2`):
1. aggiunge le colonne e l'indice;
2. copia `EVAL_FIELDS` dal contenuto alla coppia, dove `mention_entity.is_target` è vero e
   `mention_entity.entity_key = mention_enrichment.target_entity` (sottoquery correlate, portabili
   su SQLite e Postgres);
3. sostituisce il vincolo unico di `interlocution`.

Il downgrade cancella le interlocuzioni che non sono dell'ente principale, ripristina il vincolo su
`mention_id` e toglie indice e colonne.

## Motore

**Stadio degli enti** (`enrich.run_entities`): non cancella e ricrea più le righe `mention_entity`.
Fa un upsert per (`mention_id`, `entity_key`): aggiorna `kind`, `is_target` e `upload_id`, conserva la
valutazione, cancella le coppie di enti non più nominati. Se l'ente principale del contenuto cambia,
copia sul contenuto la valutazione della nuova coppia principale (D13), che può anche essere vuota.
Questa copia sostituisce l'azzeramento di `_RESET_ON_TARGET_CHANGE`.

**Classificazione** (`classifier.run_classification`): i candidati sono le coppie dei contenuti
degli utenti, non esclusi, con testo e `classified_at` vuoto (incrementale, come oggi). Il testo è
mascherato verso l'ente della coppia (`matcher.mask(text, pair.entity_key)`). L'esito si scrive
sulla coppia; se la coppia è quella principale si copia anche sul contenuto e si registra come
predizione del modello. `apply_topic_rules` e `apply_tone` lavorano per coppia, con la stessa
regola di copia. `classify_into_predictions` resta per contenuto (ente principale).
`job["total"]` conta le coppie.

**Registro** (`registry.activate`): applica D14.

**Interlocuzioni** (`interlocutions.run_interlocutions`): un candidato per coppia con
`is_interlocution` vero (post di un utente). La risposta dell'ente si abbina alla coppia di
quell'ente. Esiti come in D9. Reiterazioni, argomenti e tempi si calcolano per (utente, ente) come
oggi, con l'argomento preso dalla coppia. Si scrive una riga per coppia.

**Stato del progetto** (`params.pending_reasons`): motivo nuovo `valutazioni`, in coda all'ordine
attuale. È presente quando esistono coppie da valutare: contenuto di un utente, non escluso, con
testo, contenuto già classificato (`mention_enrichment.classified_at` non vuoto) e coppia non
classificata. L'etichetta riporta il numero: «N valutazioni per ente da fare».

## Lettura

`analytics.fetch_rows` restituisce:
- una riga per coppia dei contenuti degli utenti, inclusa se è la principale oppure è valutata
  (D5). `target_entity` è l'ente della coppia, `mention_kind` è il tipo della coppia, i campi di
  valutazione vengono dalla coppia;
- una riga per ogni post di un ente, come oggi (`target_entity` = ente autore, senza
  valutazione) (D6);
- il campo nuovo `is_primary`: vero per la coppia principale e per i post degli enti.

I filtri per ente e categoria agiscono sull'ente della riga. I filtri per argomento, giudizio e
score agiscono sulla valutazione della riga. Con `f.model` (confronto tra modelli) la lettura resta
quella di oggi: una riga per contenuto, ente principale, `is_primary` vero.

Funzioni di supporto in `app/reptech/pairs.py`:
- `row_key(r) = (r.id, r.target_entity)`: chiave di una valutazione;
- `distinct_contents(rows)`: una riga per contenuto, preferendo quella principale;
- `EVAL_FIELDS` e `copy_eval(src, dst)`.

Tutti i consumatori che oggi usano l'id del contenuto come chiave di una valutazione (`inter[r.id]`,
insiemi di id per esiti, risposte e reiterazioni) passano a `row_key`. Quelli che contano volumi,
popolarità o utenti a livello di sistema passano a `distinct_contents` (D8). Consumatori:
`analytics` (`social`, `home`, `entities_table`, `comparison`, `topic_detail`, `filters_meta`,
`_authors`, `fetch_interlocutions`, `entity_replies_to_private`, `positive_after_reiteration`),
`indicators.build`, `annual`, `reports`, `api/reptech.py` (`_load`, `reptech_mentions`).

## API e interfaccia

`GET …/mentions`: una voce per contenuto, con la lista nuova `evaluations`:
`[{entity_key, entity_name, kind, is_primary, sentiment_class, sentiment_score, topic_primary, tone,
is_interlocution}]`, ordinata come in D11. I campi di valutazione di primo livello restano quelli
dell'ente principale (compatibilità). `X-Total-Count` conta i contenuti.

Frontend: `api.ts` (`ReptechMention.evaluations`), `MentionReader.tsx` (una scheda per ente),
testi di aiuto (guida utente, guida in linea) e avviso «Dati da ricalcolare» con il motivo nuovo.

## Fuori dal progetto

- Confronto tra modelli e golden per coppia (sotto-progetto B).
- Ricalcolo dei progetti demo e rigenerazione di `demo/snapshot`: solo con assenso dell'utente.
- Corpus sintetico con più enti per testo (`ml/`): le prove usano lo scenario nuovo in
  `tests/conformita/scenari.py`.

## Prove

- Migrazione: dati di oggi → stessi numeri. La coppia principale ha la valutazione copiata, le altre
  sono vuote, il vincolo nuovo accetta due interlocuzioni sullo stesso post per enti diversi.
  Downgrade.
- Scenario «due enti» (`scenari.progetto_due_enti`): «@BancaA meglio di @BancaB, con B non riesco a
  fare un bonifico», con giudizio positivo verso A e negativo verso B (classificatore di prova che
  legge il segnaposto). Verifica: vista A, vista B, riga di sistema (contenuto contato una volta,
  due valutazioni), interlocuzione verso B con risposta di B ed esito, lettore con due schede, file
  degli indicatori, vista annuale.
- Prima del ricalcolo: numeri identici a prima e motivo «valutazioni» con il conteggio giusto. Dopo
  il ricalcolo: coppie valutate visibili e motivo sparito.
- Post di un ente che nomina un altro ente: nessuna riga nella vista dell'altro ente (D6).
- Cambio dell'ente principale con un nuovo Dizionario Enti: valutazione riusata, nessuna chiamata al
  modello (D13).
- `registry.activate`: coppie non principali di nuovo da valutare (D14).
- Secondo calcolo indipendente (`tests/conformita/ricalcolo.py`) per coppia, confrontato con il
  motore sullo scenario «due enti».
- Tutte le suite: backend, vitest, tsc, build. Confronto dei numeri della demo prima e dopo: devono
  coincidere, perché la demo ha un solo ente per testo.

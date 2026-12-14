# Prova RDI — runbook

Prova Banca d'Italia del 17/12/2026: un'ora sul Portale Gare. Training set (300), dataset di test (600) e
TASSONOMIA JSON arrivano solo quel giorno. Si consegnano tre CSV più la documentazione metodologica.

Il motore è `backend/app/reptech/core/rdi/` (lo stesso per applicazione e CLI). Tutto è parametrico:
formati, nomi delle colonne e dei campi della tassonomia si riconoscono da soli. Si possono forzare solo
le colonne di training e test, dal passo Dati («Rileggi con queste colonne»). I campi della tassonomia non
si forzano, né dall'interfaccia né dalla CLI: se non vengono riconosciuti, il passo Dati lo segnala.

Due modi di eseguirlo, stesso risultato:

- **Dallo strumento (piano A):** Monitoraggio dei modelli › Valutazione su dataset nella barra laterale
  (ruolo Supervisor, anche senza spazio di lavoro): si apre sulla scheda «Classificazione testi». Il web
  accoda il giro, il **worker ML** lo esegue, l'interfaccia mostra avanzamento ed esito.
- **Da riga di comando (piano B):** `python -m reptech_ml.rdi run …` (sotto), nessun server necessario.

**Un giro alla volta.** Il worker prende i giri in ordine di creazione e ne esegue uno solo per volta: due
giri avviati insieme non corrono in parallelo, il secondo aspetta la fine del primo.

## Dallo strumento

La pagina d'arrivo è l'elenco dei giri (stato, file, casi incerti, golden; «Riprova» sui giri falliti o
interrotti, «Elimina»), con «Nuovo giro» in alto e, in fondo, «Prova generale e scaletta del giorno».
In alto, tre semafori. Vanno controllati **prima** di aprire i file:

| Semaforo | Verde se | Se non è verde |
|---|---|---|
| Worker ML | ha dato segnale negli ultimi 2 minuti | i giri restano «In coda»: vedi sotto |
| Modello linguistico | modello impostato e chiave presente | arancione = nessun LLM (solo locale, accettabile); rosso = manca la chiave |
| Modello di embedding | già presente nel worker | se va scaricato serve rete dal worker; altrimenti scegliere «Nessuno: solo TF-IDF» |

Il semaforo «Worker ML» acceso riporta anche quanti giri sono in coda e in corso.

Se il semaforo «Worker ML» non è verde:

- **In locale:** `docker compose --profile ml up -d ml-worker`.
- **Su Azure:** `az containerapp revision list -n ca-reptech-ml -g rg-reptech -o table` (la revisione attiva
  deve essere in esecuzione, con 1 replica). Se il worker non riparte, piano B (sotto, «Comandi»).
- **Mai rilanciare `infra/azure-EY/worker-ml.sh` per aggiornare il worker:** riscrive i segreti della
  Container App e perde le chiavi LLM passate dalla shell. Per aggiornarlo si cambia solo l'immagine
  (`infra/azure-EY/README.md`).

La configurazione predefinita dei giri (modello LLM `azure/<deployment>`, endpoint e versione API di
Foundry, timeout, parallelismo, motori, embedding, cluster, Unclassified Rate, seme) è in **Amministrazione ›
Modelli AI** (solo amministratori). In *Connessioni › Deployment* si dichiarano i deployment con la
residenza dei dati («Data Zone UE» o «Global»). «Prova connessione» nel riquadro «Azure AI Foundry» di
*Connessioni*, «Prova» su un deployment, o «Prova tutti» in
*Diagnostica*, fa una chiamata reale e riporta la latenza. I profili raccolgono configurazioni pronte
(per esempio «Foundry spento»). In *Motori RDI* il gruppo **Revisione** decide quali casi sono incerti:
margine del sentiment 15 (= 0,15), banda attorno alla soglia dei topic 15 (= ±15% della soglia),
similarità minima del topic modeling 30 (= 0,30), tempo massimo per le motivazioni dell'LLM 60 s
(0 = nessuna motivazione). Non c'è più una scheda «Configurazione» nella
pagina: ciò che vale per il singolo giro si sceglie nel passo Dati.

Un giro si apre in un'area di lavoro a tutta altezza: intestazione con i 4 passi, contenuto del passo che
scorre, barra in basso con i soli pulsanti (un pulsante disattivato dice accanto perché). I passi non ancora
raggiungibili restano bloccati.

1. **Dati:** training, test, tassonomia (golden facoltativo, solo prove interne) e nome del giro. Appena ci
   sono i tre file compare quanto è stato capito: tassonomia letta, colonne riconosciute e correggibili
   («Rileggi con queste colonne»), anomalie segnalate, prime 6 righe, distribuzione del training. A destra
   la configurazione del giro (motori, modello LLM, embedding: modifiche solo per questo giro), la spunta
   «Dati reali (materiale della Banca d'Italia)» e **Usa un kit di prova** (kit finti A, B, C con il
   golden, e «Prova generale (A, B, C e Foundry spento)»). → **Avvia elaborazione**.
2. **Elaborazione:** avanzamento per task, tempo trascorso e stima residua, chiamate LLM, casi incerti
   trovati finora, registro. «Interrompi» ferma il giro; un giro fallito o interrotto ha «Riprova», che crea
   un nuovo giro con gli stessi file e la stessa configurazione. A fine giro → **Vai alla revisione**.
3. **Revisione (facoltativa):** una scheda per task con i casi incerti (prima i disaccordi), gli elementi per
   valutarli (probabilità del modello locale, verdetto e motivazione dell'LLM, esempi simili del training o
   post rappresentativi del topic) e la decisione. Ogni conferma si salva subito. Da tastiera: `1 2 3` per
   il sentiment, `↑ ↓` e `spazio` per topic e topic modeling (`-` = outlier), `Invio` conferma e passa al
   successivo, `S` salta. I casi non rivisti restano come deciso dal modello. → **Vai alla consegna**.
4. **Consegna:** scelta della versione **Con correzioni / Solo modello**; per la versione scelta contatori di
   rivisti e corretti, registro delle correzioni (ogni riga riapre il caso nella revisione), controlli §7 per
   file, punteggio sul golden se c'è, download dei singoli file. «Scarica tutto (.zip)» nella barra scarica
   la versione scelta. Gli output del modello restano sempre conservati: la metodologia dichiara quale
   versione si consegna e, con correzioni, riporta la sezione «Revisione umana».

«Elimina» nell'elenco cancella dal sistema anche i file caricati e le correzioni (il materiale non va
conservato).

Se l'LLM non risponde (chiave, rete, deployment), dopo 8 errori di chiamata di fila viene disattivato per
tutto il giro e i task restano sui motori locali. Il motivo è nel registro del giro e nella metodologia.
Se risponde a meno del 90% dei post non concorre: la metodologia non attribuisce all'LLM predizioni locali.

## Dati reali

La spunta «Dati reali (materiale della Banca d'Italia)» nel passo Dati è **spenta per default**: con il
materiale della Banca va spuntata. Con la spunta, il giro viene rifiutato all'avvio se il «Modello LLM» o
l'embedding del giro usano un deployment Azure non dichiarato «Data Zone UE» in Amministrazione › Modelli
AI › Connessioni › Deployment. Il controllo guarda i modelli impostati nel giro, non i motori scelti.

**Preparazione:** dichiarare ogni deployment usato (LLM e, se è `azure/…`, embedding) con residenza
«Data Zone UE». In Amministrazione › Modelli AI › Diagnostica la scheda «Conformità» deve dire
«Configurazione utilizzabile con dati reali».

**Se compare «Giro con dati reali bloccato: …»:** non togliere la spunta. Nella configurazione del giro
scegliere «Solo modelli locali» per sentiment e topic, svuotare «Modello LLM» e lasciare un embedding locale
(E5 multilingue large, già nel worker); poi «Avvia elaborazione». Il messaggio dice quale deployment manca.

## Cosa produce

| File | Contenuto |
|---|---|
| `predizioni_classificazione.csv` | `id;sentiment;topic` (task 1 e 2) |
| `assegnazioni_topic_modeling.csv` | `id;topic_id` (task 3, `-1` = outlier) |
| `descrizione_topic_modeling.csv` | `topic_id;nome_topic;parole_chiave` |
| `metodologia.md` | documentazione §6.4, generata da ciò che è stato fatto davvero (solo nello zip) |
| `metodologia.pdf` | la stessa documentazione in PDF: è il file da firmare digitalmente e caricare (vedi sotto se manca) |
| `report.json` | scelte, metriche in validazione incrociata, controlli §7, registro (solo nello zip) |

Nel passo Consegna si scaricano uno per uno i tre CSV e `metodologia.pdf`; «Scarica tutto (.zip)» contiene
anche `metodologia.md` e `report.json`.

Se il PDF non si è generato, il suo pulsante è disattivato con «Non presente in questo giro». Allora:
«Scarica tutto (.zip)», convertire `metodologia.md` in PDF sul portatile (con uno strumento locale, nessun
servizio online) e firmare quel PDF.

I CSV sono UTF-8 senza BOM, `;`, ogni campo tra doppi apici, `|` tra topic e parole chiave, `""` per
nessun topic. Il validatore del §7 li rilegge dal disco a fine esecuzione.

## Configurazione LLM (Azure AI Foundry)

Variabili d'ambiente (mai nel repo):

| Variabile | Per |
|---|---|
| `AZURE_API_KEY`, `AZURE_API_BASE`, `AZURE_API_VERSION` | modelli OpenAI su Azure → `azure/<deployment>` |
| `AZURE_AI_API_KEY`, `AZURE_AI_API_BASE` | altri modelli Foundry → `azure_ai/<modello>` |
| `AZURE_MODELS` | deployment disponibili nell'app, es. `azure/gpt-4.1,azure/gpt-4.1-mini` |

La chiave si può anche inserire da Amministrazione › Modelli AI › Connessioni (cifrata in DB). In questo caso
backend e worker devono avere **la stessa `APP_ENCRYPTION_KEY`**: altrimenti il worker non la decifra e
il giro parte senza LLM (il registro del giro lo dice). Endpoint e versione API si impostano anche da
Amministrazione › Modelli AI.

Prova della connessione: Amministrazione › Modelli AI › Connessioni › «Prova connessione» (riquadro
«Azure AI Foundry»), oppure «Prova» su un deployment, «Prova tutti» in Diagnostica, o un `run` con `--llm-model`.

## Comandi

La CLI è nel backend (`app.reptech.rdi_cli`), quindi è anche nell'immagine del worker. Da `ml/` resta
l'alias `python -m reptech_ml.rdi`, con gli stessi comandi.

**Piano B sul worker Azure.** Il kit si carica come sempre dall'interfaccia (Monitoraggio dei modelli ›
Valutazione su dataset → Nuovo giro, passo Dati), poi:

```bash
az containerapp exec -n ca-reptech-ml -g rg-reptech --command "python -m app.reptech.rdi_cli rerun --run <ID> --local-only"
#   --local-only     solo motori locali (Foundry spento o lento)
#   --no-embedding   solo TF-IDF + NMF (se il modello di embedding desse problemi)
```

Il giro gira nella shell con lo stesso codice del job; registro, controlli e download restano nella pagina
del giro. L'id è nell'elenco dei giri («Giro n. …») e nell'intestazione del giro.

**Non lanciare il piano B mentre il worker sta già elaborando un giro** (semaforo «Worker ML»: in corso 1).
Due processi con l'embedding su 4 GiB rischiano di esaurire la memoria. Se proprio serve, aggiungere
`--no-embedding`.

**Piano C dal portatile** (Azure non raggiungibile), da `ml/` con l'ambiente di `ml/requirements-train.txt`:

```bash
export HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false      # modello di embedding già in cache

python -m reptech_ml.rdi run --train <training> --test <test> --taxonomy <tassonomia.json> \
  --out <cartella> --llm-model azure/<deployment>

python -m reptech_ml.rdi validate --out <cartella> --test <test> --taxonomy <tassonomia.json>
```

Con `--org <id>` la CLI usa la configurazione e la chiave LLM salvate in Amministrazione › Modelli AI
(serve l'accesso al DB e la stessa `APP_ENCRYPTION_KEY`); senza, le chiavi si leggono dall'ambiente.

Opzioni: `--sentiment-engine/--topic-engine auto|local|llm` (default `auto`: vince chi ha più punti in
validazione incrociata), `--no-embedding` (solo TF-IDF + NMF, nessun modello da caricare),
`--unclassified-mode gold_positive|literal`.

Prove interne: `python -m reptech_ml.rdi_kit --out <dir> --variant A|B|C` (kit finti, formati diversi),
`python -m reptech_ml.rdi_devset --model azure/<deployment> --taxonomy <json> --out <dir>` (set realistico
generato da LLM), `python -m reptech_ml.rdi score --out <dir> --golden <golden> --taxonomy <json>`.

## Scala dei ripieghi

1. **Normale:** embedding + motori locali + LLM in gara, nomi dei topic dall'LLM.
2. **LLM giù o lento:** `--sentiment-engine local --topic-engine local` (o automatico: se l'LLM fallisce il
   task resta sul locale, i post senza risposta prendono la predizione locale).
3. **Modello di embedding non caricabile:** `--no-embedding` (TF-IDF; topic modeling con NMF).
4. **Un task si rompe:** gli altri file escono comunque; il task rotto usa il ripiego dichiarato nel report
   (classe più frequente / nessun topic / tutti `-1`) e il comando termina con codice 1.

## Scaletta dell'ora

| Minuti | Azione |
|---|---|
| prima | Semafori verdi; **coda vuota** (nessun giro «In coda» o «In esecuzione»: altrimenti aprirlo e «Interrompi»); deployment dichiarati «Data Zone UE» e «Conformità» verde in Amministrazione › Modelli AI › Diagnostica; «Prova connessione» (o «Prova tutti») riuscita; Prova generale superata (kit A, B, C e Foundry spento) |
| 0-5 | Scaricare i tre file dal portale; Monitoraggio dei modelli › Valutazione su dataset → Nuovo giro: colonne e tassonomia riconosciute nel passo Dati? Spuntare «Dati reali (materiale della Banca d'Italia)» |
| 5-7 | **Prima** il giro di riserva solo locale: «Solo modelli locali» per sentiment e topic, «Modello LLM» vuoto, embedding locale (E5) → «Avvia elaborazione» (circa 1 minuto) |
| 7-20 | **Poi** il giro principale con LLM: Nuovo giro con gli stessi file e la spunta → «Avvia elaborazione» (≈ 5-10 min). Parte quando il worker ha finito il giro di riserva |
| 20-35 | Revisione dei casi incerti (facoltativa), prima i disaccordi; i casi non rivisti restano come deciso dal modello |
| 35-45 | Consegna: controlli §7 verdi sulla versione scelta (Con correzioni / Solo modello); firma digitale di `metodologia.pdf` (PAdES o .p7m, da chi ha i poteri di firma), caricamento sul portale, «Trasmetti Risposta» |
| 45-60 | Margine. Se il giro con LLM non chiude: consegnare il giro di riserva, già completato, oppure piano B dal worker (solo se il worker non sta elaborando un giro) |

## Deploy (Azure Container Apps)

- Immagine del worker: `backend/Dockerfile.ml`, con i modelli di embedding inclusi (`PRELOAD_EMBEDDING`:
  E5 multilingue large, predefinito dei giri, e MiniLM multilingue) e gensim per la coerenza C_v. Una
  replica, nessun ingress: legge la coda dal DB ed esegue un giro alla volta.
- Stesse variabili del backend per DB, `APP_ENCRYPTION_KEY` e chiavi/endpoint LLM (come segreti).
- Il web non esegue giri (non ha torch/sklearn); `RDI_INLINE=1` solo per lo sviluppo locale.
- Le chiamate del web rispondono in pochi secondi (timeout di ingress 240 s): il lavoro è nel worker.

Sull'ambiente `infra/azure-EY` (stesso RG, ACR, PostgreSQL e segreti `~/.reptech-azure.env`):

1. `infra/azure-EY/rilascia.sh`: api e web con il codice RDI. Le migrazioni le esegue l'api all'avvio.
2. `infra/azure-EY/worker-ml.sh`, **solo la prima volta**: costruisce `reptech-ml` nel cloud e crea
   `ca-reptech-ml` (senza ingress, 1 replica, 2 vCPU / 4 Gi; si cambia con `ML_CPU`/`ML_MEMORY`, max 4 /
   8Gi su Consumption), poi aspetta «worker ML avviato» nei log. `HF_HUB_OFFLINE=1`: il modello è
   nell'immagine. Per gli aggiornamenti successivi si cambia solo l'immagine (`az acr build` +
   `az containerapp update --image`, vedi `infra/azure-EY/README.md`): rilanciare lo script riscrive i
   segreti.
3. Nell'app: Monitoraggio dei modelli › Valutazione su dataset, con il semaforo «Worker ML» verde e
   l'embedding «già nel worker».
4. Chiave Foundry da Amministrazione › Modelli AI (cifrata, letta anche dal worker), oppure esportata
   nella shell prima del passo 2 (`AZURE_API_KEY`/`AZURE_API_BASE`/`AZURE_API_VERSION` o
   `AZURE_AI_API_KEY`/`AZURE_AI_API_BASE`): lo script la salva come segreto della Container App.

## Prova generale

Dallo strumento: Monitoraggio dei modelli › Valutazione su dataset → Nuovo giro → passo Dati → **Usa un
kit di prova** › «Prova generale (A, B, C e Foundry spento)» (oppure «Prova generale e scaletta del giorno»
in fondo all'elenco dei giri › «Avvia la prova generale», o Amministrazione › Modelli AI › Diagnostica ›
«Vai alla Prova generale», che apre il passo Dati di un nuovo giro). Il server genera i kit FINTI nei tre formati
(A: CSV con `;`; B: Excel con id alfanumerici; C: CSV con `,`, etichette JSON e test in JSON), ciascuno con
il suo golden, e li accoda con la configurazione salvata. I giri della prova generale si eseguono uno
dopo l'altro. A scelta («Aggiungi un giro con Foundry spento») aggiunge un giro con Foundry
configurato ma irraggiungibile, che deve chiudersi con i motori locali dichiarandolo. La tabella mostra
durata, motori, punti stimati in validazione, punti sul golden ed esito; sotto c'è la scaletta del giorno
con le spunte. Nel passo Dati si può caricare un golden facoltativo per qualunque prova interna, oppure
usare un singolo kit (A, B o C) per provare il percorso completo fino alla consegna.

I punti sul golden misurano la catena (lettura, formati, consegna), non la qualità sui dati della Banca:
i testi dei kit sono costruiti da frammenti e sono facili.

**Esito sulla sandbox Azure (11/12/2026, 2 vCPU / 4 GiB, senza LLM):**

| Caso | Durata | §7 | Motori (sentiment / topic / TM) | Punti sul golden (sent. / topic) | Topic TM |
|---|---|---|---|---|---|
| Kit A (CSV `;`) | 55 s | OK | locale tfidf / locale tfidf / BERTopic | 10 / 9,5 | 14 |
| Kit B (Excel) | 55 s | OK | locale tfidf / locale tfidf / BERTopic | 10 / 10 | 13 |
| Kit C (CSV `,` + JSON) | 55 s | OK | locale tfidf+emb / locale tfidf / BERTopic | 10 / 10 | 10 |
| Foundry spento (kit A) | 55 s | OK | locale / locale / BERTopic: interruttore dopo 8 errori, dichiarato nel registro | 10 / 10 | 10 |

Piano B provato sul worker: `rerun --run 1 --local-only` da `az containerapp exec`, esito `done`, risultati
scaricabili dalla pagina del giro. Il numero di topic del task 3 cambia tra Mac e Azure (versioni delle
librerie): il 17 si usa SOLO Azure, l'ambiente delle prove.

Da fare con le persone: prova cronometrata con la scaletta, firma digitale vera di `metodologia.pdf`, e la
stessa prova generale con Foundry acceso appena ci sono endpoint e chiave.

## Punti aperti

- **Unclassified Rate:** non è detto se si calcola su tutti i post o solo su quelli con topic nel golden.
  Sui kit vale circa 2 punti sul task 2. Default `gold_positive`; `report.json` riporta entrambe le varianti.
- **Coherence:** la formula della Banca non è nota; si stima con C_v (o NPMI) e una mappatura provvisoria
  in percentuale.

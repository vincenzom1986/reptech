# RepTech — Manuale utente: {profile}

Versione del {date}. Questo manuale descrive i processi operativi e il modo corretto di usare la soluzione per il profilo **{profile}**. Viene aggiornato a ogni modifica della soluzione; la versione scaricata dall'applicazione è sempre quella corrente.

## 1. Accesso

### 1.1 Come si entra

- Gli utenti della Banca entrano con il pulsante **Accedi con l'account della Banca**: l'identità è verificata dai sistemi della Banca e l'identificativo è l'e-mail aziendale. Non esiste una password di RepTech da ricordare.
- Il profilo (RepTech User o RepTech Supervisor) non si sceglie e non si chiede dentro l'applicazione: è definito sui sistemi della Banca e arriva a RepTech con il flusso giornaliero dei ruoli. Chi non ha un ruolo non entra.
- Prima dell'accesso la pagina può mostrare un'informativa: se è richiesta l'accettazione, va spuntata per proseguire.
- Per uscire: pulsante **Esci** in alto a destra. La sessione scade da sola dopo un periodo di inattività.

### 1.2 Cosa vede ciascun profilo

| Sezione | RepTech User | RepTech Supervisor |
|---|---|---|
| Dashboard | sì | sì |
| Monitoraggio dei modelli | no | sì |
| Interscambio Flussi | no | sì |
| Amministrazione | no | sì |

In alto a destra, accanto al nome, è sempre indicato il proprio profilo.

## 2. Orientarsi nell'interfaccia

- **Menu a sinistra**: i gruppi si aprono e si chiudono con un clic sul titolo. Il gruppo della pagina aperta resta aperto.
- **Filtri in alto**: periodo (un mese o un anno), enti, categoria, topic, sentiment, fonte, lingua. Valgono per tutta la sezione e restano impostati passando da una pagina all'altra.
- **Aiuto**: il pulsante **Aiuto** in alto apre la spiegazione della pagina in cui ci si trova.
- **Avvisi di manutenzione**: quando è programmato un intervento che rende il servizio indisponibile, una fascia in cima alla pagina ne indica data e ora di inizio e di fine, almeno 24 ore prima.

## 3. Dashboard

### 3.1 Home

Riassume, per il periodo scelto, i numeri principali su post degli utenti, interlocuzioni e articoli.

- Le classifiche mostrano gli enti con più contenuti e con la quota più alta di contenuti negativi (solo enti con almeno 5 contenuti).
- Il grafico delle interlocuzioni esplicite confronta, per ente, quelle con e senza risposta.
- Un clic su un topic apre l'approfondimento: concentrazione per ente, andamento e parole chiave.

### 3.2 Analisi › Social e interazioni

Indicatori sui post degli utenti verso gli enti e sulle interlocuzioni, cioè i post in cui l'utente manifesta un problema.

- **Esplicita**: l'utente si rivolge all'account dell'ente. **Implicita**: l'ente è solo nominato.
- **Più enti nello stesso contenuto**: se un utente nomina più enti, ogni ente riceve il contenuto con un proprio giudizio, score, argomento, tono e interlocuzione. Nei totali di tutti gli enti il contenuto conta una volta sola per volumi, like, condivisioni e utenti; giudizi e interlocuzioni contano uno per ente. L'ente principale è il primo citato con il suo account, altrimenti il primo nominato. I post pubblicati da un ente restano solo sull'ente che li ha scritti.
- **Utente privato**: l'autore di un post che non è un ente, che non è tra gli account non privati indicati dal RepTech Supervisor (testate e giornalisti, aziende, istituzioni, associazioni) e che la fonte non dichiara come account non privato. I post degli account non privati restano nei totali; le voci «di cui utenti privati» e le risposte dell'ente a utenti privati non li contano. Nel lettore, accanto all'autore, è indicato «utente privato» oppure «account non privato» con il motivo.
- **Prima risposta**: il primo post dell'account dell'ente, in ordine di tempo, tra quelli collegati al post dell'utente dai metadati della fonte (risposta diretta o stesso thread, a qualunque distanza) e quelli che citano l'utente sulla stessa fonte entro la finestra di risposta (7 giorni, se il RepTech Supervisor non l'ha modificata). Il tempo di prima risposta si misura dal post dell'utente.
- **Reiterazione**: lo stesso utente (stesso account sulla stessa fonte) si rivolge di nuovo allo stesso ente entro la finestra di reiterazione dall'invio precedente (7 giorni, se il RepTech Supervisor non l'ha modificata). Il dato «di cui sullo stesso argomento» conta le reiterazioni che riprendono lo stesso ambito di tutela.
- **Esito positivo**: quota delle interlocuzioni con risposta che risultano risolte entro la finestra dell'esito (14 giorni dalla risposta, se il RepTech Supervisor non l'ha modificata). Nei report, «di cui dopo che l'utente ha dovuto riscrivere» conta le interlocuzioni risolte a cui è seguita una reiterazione prima dell'esito, oppure che sono esse stesse una reiterazione sullo stesso argomento; ciascuna conta una volta.
- **Tono**: come l'utente si rivolge all'ente (frustrazione, rabbia, ironia, minaccia di reclamo); passando il mouse sull'etichetta si vedono confidenza ed evidenze.
- **Anomalie**: crescite repentine di interlocuzioni, repost o like rispetto ai mesi precedenti.

In fondo alla pagina il lettore mostra i singoli contenuti, con la risposta dell'ente e l'esito. Un contenuto che nomina più enti ha una scheda per ente: prima quella dell'ente scelto nel filtro, altrimenti quella dell'ente principale. L'esito c'è anche senza risposta: se lo dà un post dell'ente che dichiara la risoluzione (per esempio citando l'utente oltre la finestra di risposta), il lettore lo spiega con «Esito positivo senza risposta: risoluzione dichiarata dall'ente il <data>, oltre la finestra di risposta». Accanto al giudizio c'è lo score di sentiment (da -1 a +1, sempre dentro l'intervallo del giudizio) e come è stato ottenuto: «dal modello» (proposto dal modello linguistico insieme al giudizio), «valore atteso sulle probabilità» oppure «valore della classe» (valore fisso del giudizio: contenuti classificati prima dello score continuo o senza uno score valido).

### 3.3 Analisi › News

Articoli di stampa che citano gli enti vigilati. Sono esclusi gli articoli senza corpo o senza titolo, con titolo troppo corto, con il solo titolo (per esempio da GDELT), le rubriche di mercato (riconosciute dal titolo) e le rassegne, gli articoli con più di 4 enti senza ambiti di tutela e i duplicati. I conteggi per motivo sono nella scheda «Arricchimento RepTech».

- **Più enti nello stesso articolo**: ogni ente nominato riceve l'articolo con un proprio giudizio, come per i post.
- **Articoli su tematiche di tutela**: con almeno un ambito del Dizionario Tematico.
- **Topic generali**: argomenti individuati automaticamente, senza regole prestabilite.
- **Anomalie**: crescite repentine di articoli su un ente o virate del sentiment verso il negativo.

### 3.4 Analisi › Confronto social/news

Confronta nel tempo volumi e sentiment di post e articoli. Post e articoli hanno due assi distinti perché i volumi differiscono di ordini di grandezza.

### 3.5 Analisi › Vista annuale

Confronta, per l'anno scelto e i due precedenti, post e interlocuzioni con i dati della Banca (rapporti, reclami, esposti, ricorsi ABF), anche ogni 100.000 rapporti.

- **Ottile**: posizione dell'ente sulle interlocuzioni ogni 100.000 rapporti (1 = meno, 8 = più), calcolata sul rango centrato: con tutti gli enti alla pari, o con un solo ente, vale 4. Per ogni anno contano gli enti del Dizionario Enti in vigore al 31/12 di quell'anno; «n.p.» indica un ente che in quell'anno non era nel perimetro.
- **Correlazione di Spearman**: quanto gli enti con più interlocuzioni hanno anche più reclami, esposti o ricorsi.

### 3.6 Enti vigilati

Tabella degli enti del Dizionario Enti con post, interlocuzioni, % negativi, articoli, risposte ed esito. Le colonne si ordinano con un clic. Il nome dell'ente apre la scheda di dettaglio, da cui si scarica anche il report annuale.

### 3.7 Report

Quattro report, in PDF, Excel o CSV, con i filtri impostati in alto:

- annuale per singolo ente vigilato;
- tematico (tutti i fenomeni o un ambito);
- periodico sull'andamento degli indicatori;
- elenco degli enti per interlocuzioni e articoli negativi.

**Procedura**: impostare i filtri, aprire **Report**, scegliere il tipo e il formato, scaricare.

## 4. Assistenza

La pagina **Dashboard › Assistenza** raccoglie tutto ciò che serve per chiedere aiuto.

- **Richiesta online**: scegliere il tipo (supporto all'uso oppure segnalazione di un malfunzionamento), la lingua (italiano o inglese), scrivere oggetto e descrizione e inviare. La richiesta riceve subito un **riferimento univoco** (ad esempio `HD-2026-000123`), da citare in ogni comunicazione successiva. Le proprie richieste restano elencate nella pagina.
- **Telefono**: numero verde per chi chiama dall'Italia: {tollfree}. Numero per chi chiama dall'estero: {international}.
- **Orario di presidio**: {hours}. Lingue: {languages}.
- **Manuale**: dalla stessa pagina si scarica questo manuale in PDF.

Nella segnalazione di un malfunzionamento conviene indicare la pagina in cui si è verificato, l'ora, i filtri impostati e il messaggio comparso. Non vanno inseriti dati personali di terzi.

## 5. Regole d'uso

- I contenuti mostrati riguardano gli enti vigilati: l'applicazione non profila i singoli autori dei post.
- I dati scaricati (report, CSV) vanno trattati secondo le regole interne della Banca.
- Ogni accesso e ogni operazione rilevante sono annotati nel registro di sicurezza.

# Requisiti di servizio: accesso federato, utenti e ruoli da file, password, avvisi, Help Desk, manuali

Guida operativa per chi installa e gestisce RepTech. Tutto ciò che la Banca definirà nella fase di impianto (tracciati dei file, numeri dell'Help Desk, referenti, parametri dell'Identity Provider) si imposta da configurazione, senza modifiche al programma.

## 1. Cosa c'è e dove

| Requisito | Dove si usa | Dove si configura |
|---|---|---|
| Accesso federato SAML 2.0 (RNF-ID-OBB-001/002) | Pagina di accesso: «Accedi con l'account della Banca» | Variabili `SAML_*` |
| Anagrafica e ruoli da file (RNF-INT-OBB-004/005, RNF-ID-OBB-004) | Amministrazione › Anagrafica e ruoli da file | Stessa pagina, «Tracciato dei file»; job giornaliero |
| Password delle utenze di amministrazione (RNF-SEC-OBB-003) | Cambio obbligato all'accesso; Dashboard › Assistenza | Variabili `PASSWORD_*`, `LOGIN_*` |
| Avvisi di manutenzione (RNF-LIV-OBB-002) | Fascia in cima a ogni pagina | Amministrazione › Avvisi di manutenzione |
| Pagina di cortesia (RNF-LIV-OBB-004) | Automatica quando il servizio non risponde | `frontend/public/cortesia.html` per il front door |
| Help Desk (RNF-LIV-OBB-006) | Dashboard › Assistenza | Amministrazione › Help Desk |
| Manuali utente (RNF-DOC-OBB-001) | Dashboard › Assistenza | Testi in `backend/app/service/manuals/` |

## 2. Accesso federato SAML 2.0

RepTech è il Service Provider, la Banca l'Identity Provider. Il flusso parte da RepTech (SP-initiated): richiesta con binding HTTP-Redirect, risposta con binding HTTP-POST. L'identificativo dell'utente è l'e-mail aziendale, confrontata in minuscolo.

**Da consegnare alla Banca**: i metadati del Service Provider, all'indirizzo `<APP_BASE_URL>/api/auth/saml/metadata` (disponibili anche prima di configurare l'IdP).

**Da ricevere dalla Banca** e impostare come variabili d'ambiente:

| Variabile | Contenuto |
|---|---|
| `SAML_IDP_SSO_URL` | Indirizzo di Single Sign-On dell'IdP. Con questa e con il certificato l'accesso federato si attiva |
| `SAML_IDP_CERT` | Certificato di firma dell'IdP, in PEM (va bene anche il solo contenuto base64) |
| `SAML_IDP_ENTITY_ID` | entityID dell'IdP: se impostato, le risposte di altri emittenti sono rifiutate |
| `SAML_EMAIL_ATTRIBUTE` | Nome dell'attributo che porta l'e-mail. Vuoto: si usa il NameID |
| `SAML_SP_ENTITY_ID`, `SAML_ACS_URL` | Solo se diversi dai default `<APP_BASE_URL>/saml` e `<APP_BASE_URL>/api/auth/saml/acs` |

**Chi entra**: solo chi è presente nell'anagrafica trasmessa dalla Banca, è attivo e ha un ruolo nel file dei ruoli. Nessun utente viene creato al momento dell'accesso. Gli utenti della Banca non possono entrare con una password.

**Controlli sulla risposta**: firma obbligatoria (sulla risposta o sull'asserzione) verificata con il solo certificato configurato; destinatario, emittente, pubblico e scadenze; risposta collegata a una richiesta emessa da RepTech e usata una sola volta. Le risposte non sollecitate (IdP-initiated) sono rifiutate. Ogni accesso, riuscito o no, è nel registro di sicurezza (evento «Accesso federato»).

**Limiti da conoscere prima del collaudo**:

- La verifica della firma XML è scritta nel programma (`backend/app/security/saml.py`) perché nell'immagine non c'è una libreria dedicata. Ha test contro firma mancante, chiave sbagliata, contenuto alterato e «signature wrapping», ma va sottoposta a revisione di sicurezza oppure sostituita con una libreria XML-DSig (richiede di aggiungere una dipendenza).
- Non sono gestiti: asserzioni cifrate, richieste firmate, Single Logout, chiavi non RSA. Se la Banca li richiede vanno aggiunti.
- Il flusso non è stato provato con un Identity Provider reale: i test usano un IdP di prova con chiave generata al momento.

## 3. Anagrafica utenti e ruoli da file

Due file completi (non a variazioni), elaborati ogni giorno: prima l'anagrafica, poi i ruoli.

- **Anagrafica**: crea i nuovi utenti (senza ruolo), recepisce le variazioni, disattiva chi non è più nel file. Gli utenti non sono cancellati. I campi diversi da e-mail e nome sono conservati come dati di anagrafica.
- **Ruoli**: una riga per utente e ruolo. Chi ha un codice di RepTech Supervisor diventa Supervisor, chi ha solo un codice di RepTech User diventa User, chi non compare resta senza ruolo e non entra.
- Le utenze locali del Fornitore non sono mai toccate dai file.
- Quando un utente perde il ruolo o l'accesso, le sue sessioni aperte vengono chiuse.

**Controlli**: file illeggibile, vuoto o senza i campi obbligatori → respinto per intero. Righe sbagliate (e-mail non valida, duplicati, ruolo sconosciuto, utente non in anagrafica) → scartate, esito «parziale». File che toglierebbe l'accesso o il ruolo a più della soglia configurata di utenti (default 50%) → respinto, perché probabilmente incompleto.

**Tracciato** (Amministrazione › Anagrafica e ruoli da file): formato CSV, JSON o XML, separatore, codifica, nome del campo dell'e-mail, campi del nome, campo del ruolo, codici che valgono User e Supervisor.

**Job giornaliero**. Il trasferimento dalla piattaforma MFT della Banca non è incluso: le specifiche (HTTPS o SFTP, credenziali, nomi dei file) arrivano nella fase di impianto. Il client MFT deposita i file in una cartella e lo scheduler lancia:

```
python -m app.service_cli inbox /percorso/della/cartella
```

Il comando elabora i file il cui nome contiene `utenti`/`anagrafica` e poi quelli con `ruoli`, li sposta in `elaborati/` e termina con 0 (riuscito), 1 (parziale) o 2 (respinto). Per un file singolo: `import-users <file>` e `import-roles <file>`. Con più organizzazioni va indicato `--org <id>`.

## 4. Password delle utenze di amministrazione

Valgono per le utenze locali (quelle del Fornitore); gli utenti della Banca non hanno password in RepTech.

| Regola | Variabile | Default |
|---|---|---|
| Lunghezza minima, con minuscole, maiuscole, cifre e caratteri speciali | `PASSWORD_MIN_LENGTH` | 15 |
| Ultime password non riutilizzabili | `PASSWORD_HISTORY` | 15 |
| Validità massima in giorni | `PASSWORD_MAX_AGE_DAYS` | 60 |
| Giorni di preavviso della scadenza | `PASSWORD_EXPIRY_NOTICE_DAYS` | 10 |
| Tentativi errati prima del blocco | `LOGIN_MAX_ATTEMPTS` | 5 |
| Durata del blocco in minuti | `LOGIN_LOCK_MINUTES` | 15 |
| Attiva o disattiva le regole (solo sviluppo) | `PASSWORD_POLICY_STRICT` | attive |

- Il capitolato ammette 20 tentativi: il default è più severo (5). Per allinearsi alla lettera impostare `LOGIN_MAX_ATTEMPTS=20`. La durata del blocco va concordata con la Banca.
- Alla scadenza, o con una password assegnata, l'utente può solo cambiarla: ogni altra operazione è rifiutata.
- Preavviso: fascia nell'applicazione negli ultimi giorni e, con lo scheduler, e-mail una volta per password: `python -m app.service_cli password-notices`.
- Le password sono conservate solo come impronta bcrypt e non compaiono mai nei messaggi né nei log.
- Le password già esistenti al rilascio contano come cambiate quel giorno. La password iniziale indicata in `ADMIN_PASSWORD` non è controllata dalle regole: va cambiata al primo accesso.

## 5. Avvisi di manutenzione e pagina di cortesia

Il Supervisor pubblica l'avviso con inizio, fine e testo facoltativo. L'avviso compare subito a tutti gli utenti in cima a ogni pagina, fino alla fine della manutenzione, e parte via e-mail ai referenti indicati nella stessa pagina. Se l'inizio è a meno di 24 ore l'applicazione lo segnala ma non lo impedisce (manutenzione indifferibile autorizzata dalla Banca).

L'e-mail parte solo con la posta in uscita configurata (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`). Senza, l'avviso è pubblicato e l'applicazione dice che l'e-mail non è partita.

Pagina di cortesia: se il backend non risponde, l'interfaccia mostra da sola una pagina di cortesia e riprova ogni 30 secondi. Per il caso in cui è giù anche l'interfaccia, `frontend/public/cortesia.html` è una pagina statica in italiano e inglese da pubblicare sul front door (non configurato qui).

## 6. Help Desk e manuali

- **Form online**: Dashboard › Assistenza. Ogni richiesta riceve un riferimento univoco `HD-<anno>-<numero>`, resta nell'elenco dell'utente e in Amministrazione › Help Desk, ed è inoltrata alla casella dell'Help Desk se configurata.
- **Numeri e orari**: numero verde, numero per l'estero, orario di presidio e lingue si impostano in Amministrazione › Help Desk e compaiono in Assistenza e nei manuali.
- RepTech non è un sistema di ticketing: registra e inoltra la richiesta, la lavorazione avviene nello strumento dell'Help Desk.
- **Manuali**: uno per RepTech User e uno per RepTech Supervisor, in italiano, PDF generato al momento. Lo User vede solo il proprio. I testi sono in `backend/app/service/manuals/user.md` e `supervisor.md` e vanno aggiornati a ogni modifica dell'interfaccia.

## 7. Rilascio

- Migrazione `e1f2a3b4c5d6`: solo aggiunte (sei tabelle, sei colonne su `users`). Provata su PostgreSQL in salita, discesa e di nuovo salita.
- Con le regole delle password attive, un'utenza locale con password scaduta deve cambiarla al primo accesso dopo 60 giorni dal rilascio.

## Dopo l'aggiornamento che introduce le reiterazioni «sullo stesso argomento»

Le reiterazioni contano ora ogni nuovo invio dello stesso utente allo stesso ente entro 7 giorni,
qualunque sia l'argomento; il dato «di cui sullo stesso argomento» corrisponde al conteggio
precedente. Dopo l'aggiornamento:

1. rilanciare l'arricchimento del progetto (Amministrazione → Acquisizione dati, scheda
   «Arricchimento RepTech», pulsante «Ricalcola»), che ricostruisce le interlocuzioni: finché non
   viene fatto, il totale mostra solo le reiterazioni sullo stesso argomento;
2. i file degli indicatori dei mesi passati, se prodotti di nuovo, riportano un numero di
   reiterazioni uguale o più alto e una colonna in più (`reiterazioni_stesso_argomento`).

## Dopo l'aggiornamento su utente, argomento assente ed esito senza risposta

Tre regole cambiano il calcolo delle interlocuzioni:

- **stesso utente** è lo stesso account sulla stessa fonte: lo stesso nome su due fonti diverse non
  dà più luogo a una reiterazione né collega i post successivi all'esito;
- **stesso argomento** richiede un argomento presente e uguale in entrambe le interlocuzioni: una
  reiterazione senza argomento resta nel totale, non nel dato «di cui sullo stesso argomento», e non
  chiude da sola in negativo la precedente;
- **l'esito si cerca anche senza risposta dell'ente**, nei 14 giorni dopo l'interlocuzione; se non
  c'è un segnale decisivo l'interlocuzione resta senza esito. Il tempo di risoluzione resta solo
  dove c'è una risposta.

Dopo l'aggiornamento:

1. rilanciare l'arricchimento del progetto (pulsante «Ricalcola», come sopra): finché non viene
   fatto, la tabella delle interlocuzioni riflette le regole precedenti. Nessuna migrazione;
2. sulla dashboard la quota di esito positivo e il tempo medio di risoluzione continuano a contare
   solo le interlocuzioni con risposta; reiterazioni ed esiti possono cambiare per le prime due regole;
3. i file degli indicatori, se prodotti di nuovo, possono riportare meno reiterazioni; le colonne
   `esito_positivo` ed `esito_negativo` contano ora tutte le interlocuzioni (con o senza risposta) e
   sono seguite da due colonne nuove, `esito_positivo_con_risposta` ed `esito_negativo_con_risposta`
   («di cui con risposta dell'ente»), che corrispondono ai valori precedenti. `esito_positivo_pct` e
   `tempo_medio_risoluzione_min` restano calcolati sulle interlocuzioni con risposta.

## Dopo l'aggiornamento su utenti per fonte, repost e like disponibili, risposte a più interlocuzioni

Regole che cambiano il calcolo (nessuna migrazione; dopo l'aggiornamento rilanciare l'arricchimento
con «Ricalcola», come sopra, e produrre di nuovo i file degli indicatori che servono):

- **utente = fonte + account ovunque**: anche nel conteggio degli utenti (distinti, con più post,
  verso più enti, più attivi) lo stesso nome su due fonti diverse sono due utenti, e l'elenco dei più
  attivi mostra la fonte accanto al nome. Una citazione `@nome` in un post dell'ente indica l'utente
  solo sulla fonte di quel post: su un'altra fonte non abbina la risposta (nemmeno nello stesso
  thread) e non collega il post all'esito. La risposta diretta dichiarata dalla fonte resta com'è.
  Le colonne `utenti_distinti`, `utenti_con_piu_post`, `utenti_verso_piu_enti` e
  `post_medi_per_utente` possono cambiare.
- **repost e like: media solo sui valori noti**. Un valore che la fonte non fornisce non conta più
  come zero: il totale somma i valori noti, la media divide per i soli post che hanno il valore ed è
  vuota se nessuno lo ha; lo zero dichiarato dalla fonte resta zero. Vale anche per l'andamento
  mensile. Nel file degli indicatori le medie (`repost_medi`, `like_medi`, `repost_medi_privati`,
  `like_medi_privati`) possono salire e ci sono due colonne nuove, `post_con_repost_disponibili`
  (dopo `repost_medi`) e `post_con_like_disponibili` (dopo `like_medi`), riferite ai post degli
  utenti verso l'ente. I totali non cambiano.
- **una risposta dell'ente vale per più interlocuzioni**. Ogni interlocuzione ha al più una prima
  risposta, la più vicina nel tempo (allora: prima il collegamento dichiarato dalla fonte, poi la
  vicinanza; dalla decisione Q16 vale la prima nel tempo, vedi l'ultima sezione), ma lo stesso post dell'ente non è più riservato a una sola interlocuzione: vale per
  tutti gli utenti che cita e, per lo stesso utente, per tutte le sue interlocuzioni precedenti
  verso quell'ente entro 7 giorni sulla stessa fonte. Il tempo di prima risposta si misura da
  ciascuna interlocuzione; un post pubblicato prima dell'interlocuzione non è mai una sua risposta.
  Interlocuzioni con risposta, quote e tempi medi di prima risposta possono salire, e con essi gli
  esiti (che si cercano dopo la risposta). I post dell'ente si contano una volta sola: «risposte a
  post di utenti privati» non raddoppia. «Passate in privato» conta le interlocuzioni la cui
  risposta invita al privato: una stessa risposta condivisa conta per ciascuna.

## Dopo l'aggiornamento sui tre tempi dell'interlocuzione e sulla lingua dedotta

Due regole nuove, ciascuna con una migrazione che aggiunge solo colonne. Dopo l'aggiornamento
rilanciare l'arricchimento con «Ricalcola», come sopra: finché non viene fatto le colonne nuove
restano vuote. I file degli indicatori prodotti di nuovo hanno tre colonne in più.

- **tre tempi: prima risposta, intervento, risoluzione** (migrazione `a3b4c5d6e7f8`, cinque colonne
  su `interlocution`). Tutti in minuti dall'interlocuzione e solo dove c'è una risposta dell'ente.
  L'**intervento** è il primo post dell'ente collegato all'interlocuzione che mostra una presa in
  carico concreta: invita a proseguire in privato oppure dichiara la risoluzione. Può essere la
  risposta stessa o un post successivo dell'ente, collegato con gli stessi criteri dell'esito ed
  entro gli stessi 14 giorni dalla risposta. La **risoluzione** è divisa in due: **dichiarata
  dall'ente** (primo post dell'ente collegato, risposta compresa, che dichiara la risoluzione; il
  solo invito in privato non conta) e **confermata dall'utente** (primo post successivo dello stesso
  utente, collegato, che conferma o ringrazia). Ciascuna delle due si valorizza se l'evento esiste,
  qualunque delle due abbia dato l'esito. Il tempo di risoluzione già esistente non cambia: resta il
  tempo fino al contenuto che dà l'esito positivo (che, dopo le correzioni descritte più avanti, può
  essere la risposta stessa quando dichiara la risoluzione). Nel file degli indicatori, dopo
  `tempo_medio_risoluzione_min`, ci sono `tempo_medio_intervento_min`,
  `tempo_medio_risoluzione_ente_min` e `tempo_medio_conferma_utente_min` (media sulle interlocuzioni
  con risposta che hanno il valore); i report hanno tre righe accanto al tempo di risoluzione e il
  lettore dei contenuti mostra i tempi presenti su ciascuna interlocuzione. Limite dichiarato:
  l'intento risolutivo dell'ente si riconosce dalle stesse formule di conferma già usate per l'esito
  («risolto», «sistemato», «rimborsato», «ora funziona»…); una presa in carico espressa in altro
  modo («ce ne occupiamo») non è un intervento, quindi intervento e risoluzione dichiarata dall'ente
  differiscono solo quando l'ente prima invita in privato.
- **lingua dedotta quando la fonte non la indica** (migrazione `b4c5d6e7f8a9`, colonna
  `language_origin` su `mention_enrichment`). Se la fonte indica la lingua resta quella, con origine
  «fonte»; la migrazione marca così tutti i contenuti che hanno già una lingua (dopo le correzioni
  descritte più avanti il valore della fonte si porta al codice a due lettere, e `und` vale «non
  indicata»). Se manca, il primo
  stadio dell'arricchimento (quello che riconosce gli enti e scorre tutti i contenuti del progetto)
  la deduce dal testo con una regola interna, senza servizi esterni: conta le parole più frequenti
  di italiano, inglese, francese, tedesco e spagnolo e sceglie la lingua che ne ha di più, nello
  stesso formato delle fonti (`it`, `en`, `fr`, `de`, `es`), con origine «dedotta». Quando il testo
  non basta (meno di tre parole, meno di due parole riconosciute, parità tra due lingue) la lingua
  vale `und`, «non determinata», sempre con origine «dedotta»: ogni contenuto ha così un valore. A
  ogni «Ricalcola» le lingue dedotte si ricalcolano, quelle della fonte non si toccano. Il filtro
  per lingua funziona come prima e offre anche «non determinata»; il lettore dei contenuti mostra la
  lingua e, se dedotta, la dicitura «dedotta dal testo». I contenuti senza lingua, che prima
  sparivano appena si filtrava per lingua, ora compaiono sotto la lingua dedotta. Limite dichiarato:
  la regola riconosce cinque lingue e i testi brevi restano spesso «non determinata».

## Dopo l'aggiornamento su esito positivo dopo reiterazione, parametri del motore e score continuo

- **esiti positivi dopo reiterazione** (nessuna migrazione, nessun «Ricalcola»: il dato si ricava
  dalla tabella delle interlocuzioni già presente). Conta le interlocuzioni che si chiudono con esito
  positivo dopo che l'utente ha dovuto riscrivere: esiste almeno una reiterazione dello stesso utente
  (stesso account sulla stessa fonte) verso lo stesso ente, di qualunque argomento, pubblicata prima
  del contenuto che dà l'esito. Una reiterazione pubblicata nello stesso istante dell'esito o dopo
  non conta; conta anche se cade in un mese diverso da quello dell'interlocuzione. Si conta su tutte
  le interlocuzioni, con o senza risposta dell'ente. Nel file degli indicatori è la colonna nuova
  `esito_positivo_dopo_reiterazione`, subito dopo `esito_positivo_con_risposta`; nei report è la
  riga «di cui dopo almeno una reiterazione dell'utente» sotto l'esito positivo. I file degli
  indicatori prodotti di nuovo hanno una colonna in più. (Regola estesa con la decisione Q15: vedi
  «Dopo l'aggiornamento su prima risposta in ordine di tempo, esiti dopo reiterazione ed esiti senza
  risposta».)
- **finestre di tempo come parametri del Supervisore** (migrazione `c5d6e7f8a9b0`, tabella nuova
  `reptech_params`: una riga per progetto con i valori salvati, chi li ha modificati e quando; solo
  aggiunte). Le tre durate che prima erano fisse sono ora parametri del progetto, in giorni interi
  tra 1 e 90: `response_window_days` (entro quanto un post dell'ente che cita l'utente vale come
  prima risposta per vicinanza; predefinito 7), `reiteration_window_days` (predefinito 7) e
  `resolution_window_days` (per quanto si cerca l'esito dopo la risposta o, senza risposta, dopo
  l'interlocuzione; predefinito 14). Un progetto senza riga usa i predefiniti: dopo l'aggiornamento
  non cambia nulla finché nessuno salva un valore diverso. La risposta diretta dichiarata dalla fonte
  (e lo stesso thread con citazione) vale a qualunque distanza, come prima.
  **Dove si trovano**: Amministrazione → Acquisizione dati, riquadro «Parametri del motore», sotto la
  scheda «Arricchimento RepTech». Li leggono tutti gli utenti del progetto, li modifica solo il
  RepTech Supervisor (API `GET` e `PUT /projects/{id}/reptech/params`); ogni modifica è nel registro
  delle attività come «Parametri del motore» (`config.reptech_params`), con i valori di prima e di dopo.
  **Serve «Ricalcola»**: il salvataggio non tocca i dati. Interlocuzioni, risposte, reiterazioni ed
  esiti cambiano solo quando si rilancia l'arricchimento con «Ricalcola»; fino ad allora il riquadro
  avvisa «dati da ricalcolare» con il motivo («parametri modificati») e mostra i valori in uso.
  **Valori riportati con i dati**: il file degli indicatori del flusso social riporta nel foglio
  «Informazioni» `finestra_risposta_giorni`, `finestra_reiterazione_giorni` e `finestra_esito_giorni`
  (i valori dell'ultimo ricalcolo, cioè quelli con cui i numeri del file sono stati calcolati, più una
  nota se il Supervisore ne ha salvati di diversi non ancora applicati) e la legenda della colonna
  `reiterazioni` cita la finestra in uso; i report hanno la riga «Finestre del motore (giorni)» tra le
  informazioni. Il CSV degli indicatori contiene solo i dati, come già per modello e data di
  produzione: chi ha bisogno delle finestre usi il formato Excel. Le colonne dei file non cambiano.
- **score di sentiment continuo** (RF-SOCIAL-OBB-010; migrazione `d6e7f8a9b0c1`, colonna nuova
  `sentiment_score_method` su `mention_enrichment` e su `mention_prediction`; solo aggiunte). Lo score
  non è più soltanto il valore fisso della classe (-1, -0,5, 0, 0,5, 1):
  - il modello linguistico restituisce, nella stessa risposta, la classe e uno score tra -1 e 1 (le
    istruzioni spiegano l'intervallo di ciascuna classe; versione delle istruzioni `v3`). Se lo score
    è un numero tra -1 e 1 lo si usa: metodo **«modello»**;
  - se un classificatore fornisce le probabilità delle cinque classi, lo score è il loro valore
    atteso: metodo **«valore_atteso»** (oggi nessun classificatore installato le fornisce: la regola
    è pronta per il modello addestrato);
  - se lo score manca, non è un numero o è fuori da [-1, 1] vale il valore fisso della classe:
    metodo **«classe»**. Vale anche per il classificatore lessicale di ripiego.
  In tutti i casi comanda la classe: lo score è riportato dentro il suo intervallo (fortemente
  negativo da -1 a -0,6; negativo oltre -0,6 fino a -0,2; neutro tra -0,2 e 0,2 esclusi; positivo da
  0,2 a 0,6 escluso; fortemente positivo da 0,6 a 1) e arrotondato a due decimali per i post, uno
  per le news. Quando l'affinamento del tono corregge la classe, lo score proposto (o già salvato)
  resta e viene riportato nell'intervallo della nuova classe, con il metodo d'origine; uno score
  «valore della classe» prende il valore fisso della nuova classe.
  **Contenuti già classificati**: la migrazione marca «classe» tutte le righe che hanno uno score, e
  quelle restano «valore della classe», con lo score di prima, finché non vengono riclassificate.
  «Ricalcola» classifica solo i contenuti nuovi: non riclassifica lo storico e non cambia gli score
  esistenti. Per avere lo score continuo sullo storico serve una nuova classificazione con un
  modello linguistico (Monitoraggio modelli → classificazione con un modello, poi attivazione), che
  ha un costo: va decisa a parte. Gli score medi della dashboard e dei file degli indicatori cambiano
  quindi solo man mano che arrivano contenuti nuovi o dopo una riclassificazione.
  Il lettore dei contenuti mostra il metodo accanto allo score («dal modello», «valore atteso sulle
  probabilità», «valore della classe»). Limite dichiarato: se l'affinamento del tono viene poi
  annullato da una regola cambiata, lo score torna nell'intervallo della classe originale partendo
  dal valore salvato (già vincolato), non da quello proposto in origine, che non è conservato a parte.

## Dopo l'aggiornamento sugli utenti privati e gli account non privati

Con il rilascio che porta la migrazione `e7f8a9b0c1d2` (tabella nuova `non_private_account`, colonna
nuova `author_type` su `mentions`, colonna nuova `non_private_reason` su `mention_enrichment`; solo
aggiunte) cambia la definizione di «utente privato» (RF-SOCIAL-OBB-012, -013, -014):

- **regola**. Un autore è «utente privato» se è l'autore di un post, non è l'account di un ente del
  Dizionario Enti e non ricade in nessuno di questi due casi:
  1. è nell'**elenco degli account non privati** del progetto. Lo stesso account è la coppia fonte +
     account, come per reiterazioni e risposte: il confronto è sulla fonte senza maiuscole né spazi
     ai bordi e sull'account senza `@` e in minuscolo. Lo stesso nome su un'altra fonte è un altro
     account e resta privato;
  2. la fonte dichiara un **tipo di account** che rientra tra i valori «non privati» del progetto
     (confronto senza maiuscole né spazi ai bordi).
  Con elenco vuoto e nessun tipo dichiarato tutti restano privati, come prima: dopo il rilascio i
  numeri non cambiano finché non si compila l'elenco o non si caricano dati con il tipo di account.
  Enti e articoli non cambiano.
- **che cosa cambia nei numeri**. I totali restano gli stessi (post, espliciti e impliciti, score,
  repost, like, interlocuzioni, post degli enti). Cambiano solo le «separate evidenze» dei privati
  (`post_utenti_privati`, `post_espliciti_privati`, `post_impliciti_privati`, `score_medio_privati`,
  repost e like dei privati, `topic_principali_privati`) e le risposte dell'ente a utenti privati
  (`post_ente_risposte_privati`): una risposta a un account non privato non è più contata lì.
- **dove si gestisce l'elenco**. Amministrazione › Acquisizione dati, riquadro «Account non privati»,
  sotto «Parametri del motore»: tabella (fonte, account, categoria, nota, inserito da, data),
  aggiunta, rimozione, caricamento da CSV. La categoria è obbligatoria: `testata` (comprende i
  giornalisti), `azienda`, `istituzione`, `associazione`, `altro`. La pagina è del RepTech
  Supervisor, il solo che può modificare l'elenco (in lettura l'API risponde a chi vede il progetto,
  come per i parametri del motore); ogni modifica è nel registro delle attività (evento «Account non
  privati», `config.non_private_accounts`, con azione, fonte, account e categoria). L'elenco è del
  progetto e viene cancellato con il progetto.
  API: `GET` e `POST /projects/{id}/reptech/non-private-accounts`, `DELETE
  /projects/{id}/reptech/non-private-accounts/{voce}`, `POST
  /projects/{id}/reptech/non-private-accounts/import`.
- **formato del CSV**. Prima riga con le colonne `fonte`, `account`, `categoria`, `nota` (in
  qualsiasi ordine; la nota può mancare), separatore `;` oppure `,`, codifica UTF-8. Esempio:

  ```
  fonte;account;categoria;nota
  Twitter;@testata_esempio;testata;quotidiano nazionale
  Facebook;Comune di Esempio;istituzione;
  ```

  Le righe valide si aggiungono anche se altre non lo sono. Le righe non valide (fonte o account
  mancanti, categoria non ammessa, troppe colonne; fonte oltre 64 caratteri, account oltre 100, nota
  oltre 200; caratteri di controllo, compreso il carattere NUL, in fonte, account o nota) tornano
  nel riepilogo con numero di riga e motivo. I doppioni, cioè le righe già presenti in elenco o
  ripetute nel file, si ignorano e si contano. Un file senza le tre colonne richieste, o con un campo
  oltre il limite del lettore CSV (circa 128 000 caratteri), viene rifiutato per intero. Le stesse
  regole valgono per l'aggiunta di una voce dalla pagina o dall'API, che accetta solo testi
  (un elenco o un oggetto al posto di fonte, account, categoria o nota → errore 422). Anche i
  parametri del motore rispondono 422 a un valore che non è un intero scritto con le sole cifre
  0-9 (per esempio «²»).
- **tipo di account dichiarato dalla fonte**. Al caricamento dei dati la colonna con il tipo di
  account («Author Type», «Account Type», «User Type», «Tipo account», «Tipo autore» e simili) è
  riconosciuta come campo `author_type`. I valori che significano «non privato» sono un parametro
  del motore (`non_private_author_types`, riquadro «Parametri del motore», un valore per riga);
  predefiniti: business, company, organization, brand, media, government, azienda, organizzazione,
  istituzione, testata. La lista vuota spegne questo criterio. I contenuti già caricati non hanno il
  tipo di account: per averlo vanno ricaricati dalla fonte.
- **serve «Ricalcola»**. Una modifica all'elenco o ai tipi non tocca i dati: chi è privato si decide
  quando si rilancia l'arricchimento con «Ricalcola» (un nuovo caricamento di dati lo rilancia da
  sé). Togliendo una voce e ricalcolando l'autore torna privato. Dopo ogni modifica all'elenco
  (aggiunta, rimozione, caricamento da CSV con almeno una riga aggiunta) il riquadro dell'elenco e
  quello dei parametri avvisano «dati da ricalcolare» con il motivo «elenco account non privati
  modificato», finché il ricalcolo non riesegue lo stadio degli enti.
- **motivo riportato**. Per ogni post degli utenti resta scritto perché l'autore non è privato:
  `elenco:<categoria>` oppure `fonte:<tipo dichiarato>`; se valgono entrambi prevale l'elenco. Il
  lettore dei contenuti mostra «utente privato», «account non privato: <categoria>» oppure «account
  non privato (dichiarato dalla fonte: <valore>)».
- **raccomandazione**. Inserire nell'elenco solo account con un ruolo pubblico o professionale
  (testate e giornalisti che scrivono in quella veste, aziende, istituzioni, associazioni). Nel
  dubbio l'account resta privato: la nota serve a motivare la scelta per chi rilegge l'elenco.
- **dati dimostrativi**. `python -m reptech_ml.demo_seed` carica quattro account non privati scelti
  tra gli autori dell'export dimostrativo (due a cui un ente ha risposto, due no; categorie testata,
  azienda, istituzione, associazione), così la distinzione si vede. La copia in `demo/snapshot` è
  precedente e non li contiene.

## Dopo l'aggiornamento sulle correzioni del motore delle interlocuzioni

Nessuna migrazione. Le regole qui sotto cambiano il calcolo: dopo l'aggiornamento rilanciare
l'arricchimento con «Ricalcola» e produrre di nuovo i file degli indicatori che servono.

- **un'interlocuzione successiva su altro argomento non dà l'esito alla precedente**. Fra i post
  successivi dello stesso utente, quelli che sono a loro volta interlocuzioni sono collegati
  all'interlocuzione da valutare per il solo fatto di essere rivolti allo stesso ente sullo stesso
  canale soltanto se hanno lo stesso argomento principale (presente e uguale in entrambe, come per la
  reiterazione «sullo stesso argomento»), a qualunque distanza entro la finestra dell'esito. Prima
  l'esclusione valeva solo per le reiterazioni su altro argomento e per post, non per coppia: con A
  (conti), B (app) e C (conti) entro una settimana, C chiudeva in negativo B; e un'interlocuzione su
  altro argomento oltre la finestra di reiterazione chiudeva la precedente. La risposta diretta
  dichiarata dalla fonte e lo stesso thread restano collegamenti validi per qualunque argomento; i
  post dell'utente che non sono interlocuzioni restano collegati come prima. Gli esiti negativi
  possono diminuire.
- **stesso utente nelle forme normalizzate ovunque**. Lo stesso utente è la fonte senza maiuscole né
  spazi ai bordi più l'account senza `@` iniziale, senza maiuscole né spazi ai bordi, anche nel
  conteggio degli utenti (`Anna`, `anna` e `@anna` sulla stessa fonte sono un utente: prima erano
  tre) e nella ricerca dei post successivi per l'esito (prima un «grazie, risolto» di `anna` in
  risposta a un'interlocuzione di `Anna` non veniva letto). L'elenco dei più attivi mostra il nome
  nella forma scritta più frequente (a parità, quella del primo post). Un autore vuoto, o fatto solo
  di spazi o di `@`, non è nessuno: non conta tra gli utenti e due autori vuoti non sono lo stesso
  utente. Le colonne `utenti_distinti`, `utenti_con_piu_post`, `utenti_verso_piu_enti` e
  `post_medi_per_utente` possono diminuire; gli esiti possono cambiare.
- **la risposta che dichiara la risoluzione dà l'esito** (decisione del committente). Prima l'esito si
  cercava solo nei contenuti pubblicati dopo la risposta, e il testo della risposta contava solo per
  il passaggio in privato. Ora, se la prima risposta abbinata dichiara la risoluzione (le stesse
  formule di conferma dell'ente già usate per l'esito: «risolto», «sistemato», «rimborsato», «ora
  funziona»…), l'esito è positivo e il contenuto che lo dà è la risposta stessa: il tempo di
  risoluzione è il tempo di prima risposta e coincide con il tempo di risoluzione dichiarata
  dall'ente. Salvo smentita: se nella finestra dell'esito dopo la risposta l'utente pubblica un post
  collegato con segnale negativo, o riapre sullo stesso argomento, l'esito è negativo e il contenuto
  è la prima smentita (anche se prima aveva ringraziato). Un «grazie» successivo non cambia nulla.
  Una risposta che non dichiara la risoluzione si tratta come prima. Esiti positivi e tempo medio di
  risoluzione possono cambiare (meno «non determinato», tempi più brevi).
- **lingua della fonte normalizzata**. Al ricalcolo, una lingua indicata dalla fonte come `und`,
  vuota o fatta di spazi vale «non indicata»: si deduce dal testo, con origine «dedotta». Le altre si
  portano al codice a due lettere minuscolo: `IT`, ` it `, `it-IT`, `it_IT` diventano `it`; per le
  cinque lingue riconosciute anche i codici a tre lettere comuni (`ita`, `eng`, `fra`/`fre`,
  `deu`/`ger`, `spa`). Un valore non riconoscibile resta com'è, in minuscolo, con origine «fonte».
  Il filtro per lingua non mostra più varianti della stessa lingua.
- **dati da ricalcolare segnalati**. Prima, dopo un aggiornamento del software i dati restavano
  calcolati con le regole vecchie finché non si premeva «Ricalcola», senza alcun avviso, e una
  modifica all'elenco degli account non privati non accendeva l'avviso. Ora il motore ha una versione
  delle regole (`RULES_VERSION` in `app/reptech/params.py`, da cambiare a ogni rilascio che cambia una
  regola di calcolo): ciascuno dei due stadi del ricalcolo (enti e interlocuzioni) la annota con i
  valori usati nella riga dei parametri del progetto (chiave interna `_applied` del JSON; la riga si
  crea se manca, senza valori salvati), e ogni modifica all'elenco degli account non privati annota
  una revisione (chiave interna `_non_private_rev`) che lo stadio degli enti riporta come applicata.
  I dati sono «da ricalcolare» se manca la versione o è diversa da quella corrente («regole del motore
  aggiornate»), se i valori salvati non sono quelli applicati («parametri modificati») o se l'elenco
  è cambiato dopo l'ultimo stadio degli enti («elenco account non privati modificato»). Lo mostrano,
  con il motivo, il riquadro «Parametri del motore», il riquadro «Account non privati», il foglio
  «Informazioni» del file degli indicatori (voce nuova `stato_dei_dati`) e le informazioni dei report
  (riga «Stato dei dati»). Le API `GET /projects/{id}/reptech/params` e `.../non-private-accounts`
  riportano `pending_recalc` e `pending_reasons`. Il secondo calcolo di conformità legge le finestre
  e i tipi di account APPLICATI, non quelli salvati.

**Dopo il rilascio** tutti i progetti esistenti mostrano «dati da ricalcolare» (motivo «regole del
motore aggiornate») finché non si esegue «Ricalcola»: farlo per ogni progetto.

## Dopo l'aggiornamento su prima risposta in ordine di tempo, esiti dopo reiterazione ed esiti senza risposta

Tre regole del motore cambiano per decisione del committente (Q15, Q16, Q17). Nessuna migrazione,
nessuna colonna nuova: le informazioni si ricavano dalla tabella delle interlocuzioni già presente.

- **esiti positivi dopo reiterazione** (decisione Q15). Prima contava solo l'interlocuzione positiva
  a cui puntava almeno una reiterazione dello stesso utente pubblicata prima del contenuto che dà
  l'esito. Ora conta anche l'interlocuzione positiva che è essa stessa una reiterazione sullo stesso
  argomento di una precedente (`reiteration_same_topic`): l'utente ha dovuto riscrivere sullo stesso
  argomento e questa volta ha ottenuto la soluzione. Una reiterazione su altro argomento non conta da
  sola (è un problema nuovo). Ogni interlocuzione conta una volta: in una catena A → B, con B che
  riscrive A sullo stesso argomento e si chiude in positivo, conta B; A conta solo se è positiva e B è
  pubblicata prima del suo esito (la regola di prima). Il dato si ricalcola alla lettura, senza
  «Ricalcola». La colonna `esito_positivo_dopo_reiterazione` ha la descrizione aggiornata; nei report
  la riga diventa «di cui dopo che l'utente ha dovuto riscrivere (reiterazione prima dell'esito o
  sullo stesso argomento)». Il numero può solo crescere.
- **prima risposta = la prima nel tempo** (decisione Q16; serve «Ricalcola»). Prima, tra i candidati,
  il collegamento dichiarato dalla fonte (risposta diretta, oppure stesso thread con citazione
  dell'utente) prevaleva sempre sulla vicinanza (post dell'ente che cita l'utente sulla stessa fonte
  entro la finestra di risposta), anche se arrivava dopo. Ora la prima risposta è il candidato valido
  pubblicato per primo, qualunque sia il metodo: il collegamento dichiarato vale a qualunque
  distanza, la vicinanza solo entro la finestra di risposta, come prima. A parità di istante prevale
  il collegamento dichiarato, poi il post con l'id più basso. Il metodo indicato («dai metadati del
  thread» o «stimata») è quello del post scelto. Esempio: citazione dell'utente dopo 2 ore e
  risposta diretta dopo 5 ore → prima risposta la citazione, tempo di prima risposta 2 ore. Tempi
  medi di prima risposta possono scendere; cambiando la risposta possono cambiare anche gli esiti,
  che si cercano dopo la risposta, e i tempi di intervento e di risoluzione. La versione delle regole
  del motore passa a `2026-12-14`: dopo il rilascio i progetti esistenti mostrano «dati da
  ricalcolare» (motivo «regole del motore aggiornate») finché non si esegue «Ricalcola».
- **esito positivo senza risposta dato da un post dell'ente: spiegazione** (decisione Q17; la regola
  dell'esito non cambia). Senza risposta abbinata l'esito si cerca nella finestra dell'esito
  dall'interlocuzione, e un post dell'ente collegato (che cita l'utente sulla stessa fonte, sta nello
  stesso thread o risponde a un post collegato dell'utente) può dare l'esito positivo se dichiara la
  risoluzione. Succede soprattutto quando l'ente cita l'utente oltre la finestra di risposta: quel
  post non è più una risposta, ma chiude l'interlocuzione. Ora lo si spiega, ricavandolo dai dati già
  salvati (nessuna risposta, esito positivo, contenuto dell'esito pubblicato da un account dell'ente):
  il lettore dei contenuti mostra «Esito positivo senza risposta: risoluzione dichiarata dall'ente il
  <data>, oltre la finestra di risposta» (data dell'esito, UTC). Se il post dell'ente è pubblicato
  entro la finestra di risposta applicata (stesso thread senza citazione, risposta a un altro post
  dell'utente) la frase finisce invece con «in un post collegato all'interlocuzione ma non abbinato
  come risposta». Quando l'esito positivo senza risposta viene da un post dell'utente («grazie,
  risolto») non compare alcuna frase sull'ente. L'API del lettore (`GET
  /projects/{id}/reptech/mentions`) riporta nell'interlocuzione `outcome_at`, `outcome_by` («ente» o
  «utente») e `outcome_note`. Il file degli indicatori non ha righe per interlocuzione: il foglio
  «Informazioni» ha la voce nuova `esito_positivo_senza_risposta` (quante interlocuzioni del mese,
  tutti gli enti, hanno questo esito, e la spiegazione) e la legenda di `esito_positivo` lo cita. Le
  colonne e i valori del file non cambiano.


## Dopo l'aggiornamento sulle esclusioni degli articoli e sulle colonne di tutela del file news

Le regole che tolgono un articolo dal dataset di interesse (RF-NEWS-OBB-002) cambiano per decisione
del committente (I17, I18, I19) e il file degli indicatori news ha cinque colonne nuove (I20,
RF-NEWS-OBB-006). Nessuna migrazione.

- **regole di esclusione, nell'ordine in cui il motore le applica**. Un articolo escluso ha un solo
  motivo, il primo che vale; tra parentesi il nome che compare nella scheda «Arricchimento RepTech»
  (Amministrazione › Acquisizione dati), nella riga «Esclusi: …» al termine del ricalcolo:
  1. corpo assente o più corto di 3 caratteri («articoli senza corpo»);
  2. titolo assente o fatto di soli spazi («articoli senza titolo»). Prima un articolo senza titolo
     restava e si escludeva solo un titolo presente ma corto: ora è escluso;
  3. titolo più corto di 3 caratteri («titoli troppo corti»);
  4. corpo uguale al titolo, senza contare maiuscole, link e punteggiatura («articoli con il solo
     titolo»): è il caso delle fonti che danno solo il titolo e lo ripetono come testo. Regola nuova;
  5. rubriche e rassegne («rubriche, rassegne e quotazioni»). Le espressioni di mercato («borsa:» a
     inizio titolo, «ftse mib», «piazza affari», «quotazioni», «chiusura dei mercati») contano solo
     nel **titolo**; i segni di rassegna («rassegna stampa», «rassegna:», «le notizie del giorno»)
     nel titolo o nei primi 300 caratteri del corpo. Prima anche le espressioni di mercato si
     cercavano all'inizio del corpo, e un articolo che diceva per esempio «quotata a Piazza Affari»
     veniva escluso: ora resta;
  6. più di 4 enti citati senza alcun ambito di tutela («articoli che citano troppi enti»). La soglia
     resta, ma l'articolo che tocca almeno un ambito del Dizionario Tematico (le regole a parole
     chiave della versione valida alla data dell'articolo, su titolo e corpo) non è più escluso;
  7. duplicati («articoli duplicati»): stesso titolo e stesso corpo, senza contare maiuscole, link e
     punteggiatura. Resta il più vecchio.
- **avviso al caricamento**. Quando un file di un progetto RepTech contiene articoli senza titolo,
  il riepilogo del caricamento riporta tra gli avvisi «N articoli senza titolo: saranno esclusi dagli
  indicatori (RF-NEWS-OBB-002)». Il caricamento prosegue: l'avviso serve a scoprire subito un export
  senza la colonna del titolo o con la colonna mappata male.
- **effetto sulle fonti automatiche**. GDELT fornisce solo il titolo dell'articolo, che diventa
  anche il testo: tutti i suoi articoli sono esclusi come «articoli con il solo titolo». Lo stesso
  vale per gli articoli dei feed RSS che non hanno testo (né contenuto né descrizione). Un feed RSS
  senza titolo dà invece «articoli senza titolo». Per avere news negli indicatori servono fonti che
  portano il testo dell'articolo: export con titolo e corpo, feed RSS con contenuto o descrizione.
  GDELT resta utile per vedere in Righe importate che cosa esce sugli enti, non per gli indicatori.
- **colonne nuove del file news**. Dopo le `n_<classe>` ci sono `articoli_tutela_fortemente_negativo`,
  `articoli_tutela_negativo`, `articoli_tutela_neutro`, `articoli_tutela_positivo` e
  `articoli_tutela_fortemente_positivo` («Articoli su tematiche di tutela con giudizio '<classe>'»):
  la ripartizione per giudizio dei soli articoli su tematiche di tutela, la stessa della pagina News.
  La loro somma è `articoli_tutela`, meno gli eventuali articoli non ancora classificati. Le altre
  colonne non cambiano.
- **dati esistenti**. Le esclusioni si ricalcolano su tutte le righe a ogni arricchimento: dopo il
  rilascio rilanciare l'arricchimento di ogni progetto con «Ricalcola» (vedi sopra). Finché non
  viene fatto valgono i motivi di prima. Gli articoli che rientrano nel dataset di interesse non
  erano mai stati classificati e vengono classificati in quel momento, con il modello in uso.
  La versione delle regole del motore passa a `2026-12-15`: dopo il rilascio i progetti esistenti
  mostrano «dati da ricalcolare» (motivo «regole del motore aggiornate») finché non si esegue
  «Ricalcola».
- **indicatori dei mesi passati**. Se il file news di un mese passato viene prodotto di nuovo, gli
  indicatori possono cambiare: più articoli inclusi per le rubriche (espressioni di mercato solo nel
  titolo) e per gli articoli con più di 4 enti che toccano un ambito di tutela; meno articoli per il
  titolo assente e per il solo titolo. Con loro cambiano quote, score medi e ripartizioni per giudizio.

## Dopo l'aggiornamento della vista annuale: ottile e perimetro degli enti per anno

La vista annuale (RF-WEB-DASH-VIS-OBB-004) cambia per decisione del committente (I21, I22). Nessuna
migrazione e nessun ricalcolo: la vista si calcola a ogni apertura della pagina, quindi i numeri
nuovi si vedono subito dopo la pubblicazione (al più dopo il riavvio del servizio, che svuota la
cache dei pannelli).

- **ottile a rango centrato**. Gli enti si ordinano per interlocuzioni ogni 100.000 rapporti
  (rango 1 = il valore più basso; i pari merito prendono il rango medio) e l'ottile è
  ⌈8·(rango − ½)/n⌉, almeno 1. La scala è simmetrica: il più basso e il più alto stanno alla stessa
  distanza dagli estremi. Esempi: con 6 enti 1, 2, 4, 5, 6, 8; con 8 enti 1…8; con 9 enti
  1, 2, 3, 4, 4, 5, 6, 7, 8; tutti a pari merito, o un solo ente, 4. Prima l'ottile era ⌈8·rango/n⌉:
  con 6 enti il più basso aveva 2 e il più alto 8, e tutti a pari merito avevano 6.
- **enti di ogni anno**. Per ciascuno dei tre anni gli enti sono quelli della versione del Dizionario
  Enti in vigore al 31/12 di quell'anno; per gli anni precedenti alla prima versione vale la più
  vecchia. Post, interlocuzioni, totali, mediane, ottili e correlazioni dell'anno contano solo quegli
  enti: i post di un ente uscito dal perimetro restano nell'anno in cui c'era, un ente entrato dopo
  non compare negli anni precedenti. Prima tutti e tre gli anni usavano l'ultima versione. Nome e
  categoria mostrati sono quelli dell'ultima versione (per un ente che non c'è più, quelli della
  versione dell'anno); il filtro per categoria usa la categoria che l'ente aveva in quell'anno.
- **«n.p.» nella tabella degli ottili**. La tabella elenca gli enti di tutti e tre gli anni; per un
  anno in cui l'ente non era nel perimetro le celle mostrano «n.p.» e sotto la tabella compare la
  nota che lo spiega. Gli enti esclusi da un filtro per ente o per categoria non risultano «n.p.».
- **cestinare una versione del Dizionario Enti**. La cache della vista si rinnova quando si carica una
  versione nuova, non quando se ne cestina una: dopo aver cestinato una versione, riavviare il
  servizio (o attendere il riavvio) per vedere il perimetro aggiornato.
- **report annuale per ente**. Usa la stessa vista: per gli anni in cui l'ente non era nel perimetro la
  riga dell'anno non compare.

## Dopo l'aggiornamento: contenuti che nominano più enti

Un post o un articolo può nominare più enti. Prima riceveva una valutazione sola, per un solo ente
(l'ente principale: il primo citato con il suo account, altrimenti il primo nominato); gli altri enti
non ricevevano quel contenuto. Ora ogni ente nominato in un contenuto di un utente ha la sua
valutazione: giudizio, score, argomento, tono e interlocuzione sì/no. Il testo è lo stesso; cambia
l'ente verso cui si giudica. Decisioni del committente I4 e I16 (anche per le news), I23 e I24.

- **migrazione `f8a9b0c1d2e3`** (dopo `e7f8a9b0c1d2`; solo aggiunte e un vincolo cambiato). Aggiunge
  i campi della valutazione su `mention_entity`, una riga per coppia contenuto + ente. La valutazione
  che il contenuto ha già viene copiata sulla coppia dell'ente principale. Le coppie degli altri enti
  restano «da valutare». Le interlocuzioni diventano una per contenuto e per ente: lo stesso post può
  avere un'interlocuzione verso un ente e una verso un altro.
- **i numeri non cambiano finché non si ricalcola** (I23). Una coppia «da valutare» non entra negli
  indicatori. Dopo la migrazione dashboard, report e file degli indicatori mostrano quindi gli stessi
  numeri di prima. La versione delle regole del motore non cambia.
- **avviso «dati da ricalcolare»**. Finché ci sono coppie da valutare, il riquadro «Parametri del
  motore» (Amministrazione → Acquisizione dati) avvisa «dati da ricalcolare» con il motivo
  «N valutazioni per ente da fare». Contano solo le coppie dei contenuti degli utenti, non esclusi,
  né spam né duplicati, con testo e già classificati. L'avviso sparisce dopo «Ricalcola».
- **«Ricalcola» ha un costo se si usa la chiave del modello linguistico**. Valuta tutte le coppie da
  fare: una chiamata al modello per ogni valutazione. Con il classificatore di ripiego (senza chiave)
  non costa nulla. Prima di avviarlo, contare le valutazioni indicate nell'avviso e chiedere l'assenso
  del responsabile. Il servizio non lo avvia mai da solo: gli arricchimenti automatici (dopo un
  import, un nuovo dizionario o una cancellazione per conservazione) valutano solo i contenuti
  nuovi, con tutti i loro enti, e lasciano le valutazioni arretrate a «Ricalcola».
- **cosa cambia nei numeri dopo «Ricalcola»**:
  - nella vista di un ente compaiono anche i contenuti che lo nominano senza esserne l'ente
    principale, con la valutazione verso quell'ente. Lo stesso vale per la tabella degli enti, per i
    report per ente e per le righe per ente dei file degli indicatori;
  - nella riga di sistema e nei totali fra enti (anche nella vista annuale) volumi, like,
    condivisioni, utenti distinti e post espliciti o impliciti contano ogni contenuto **una volta
    sola**. Giudizi, score, argomenti, tono e interlocuzioni (con risposte, esiti, tempi e
    reiterazioni) contano **una volta per valutazione**: un post che nomina due enti dà due giudizi;
  - «utenti verso più enti» conta anche l'utente che nomina due enti in un solo post;
  - nel lettore dei contenuti un contenuto compare se almeno una delle sue valutazioni rispetta i
    filtri. Mostra una scheda per ogni ente valutato: prima l'ente filtrato, se c'è un filtro per
    ente, altrimenti l'ente principale. Il numero di risultati conta i contenuti.
- **post degli enti** (I24). Un post pubblicato da un ente resta solo sull'ente autore, senza
  giudizio, come prima. Gli altri enti che nomina non lo ricevono, né nei volumi né nei giudizi.
- **attivare un altro modello dal registro** (Monitoraggio modelli → classificazione con un modello,
  poi attivazione). Il modello nuovo ha valutato solo l'ente principale di ogni contenuto. Le
  valutazioni degli altri enti tornano quindi «da valutare»: escono dagli indicatori e ricompare
  l'avviso, finché non si esegue «Ricalcola». Così nessun indicatore mescola i giudizi di due modelli.
- **cosa resta sull'ente principale**. Il confronto tra modelli, il campione di riferimento, le
  predizioni del registro e l'export grezzo usano ancora una valutazione per contenuto, quella
  dell'ente principale. Anche i topic generali (argomenti trovati senza regole) restano uno per
  contenuto.
- **nuova versione del Dizionario Enti**. Se cambia l'ente principale di un contenuto e la coppia del
  nuovo ente principale è già valutata, la sua valutazione diventa quella del contenuto senza
  chiamare il modello. Le predizioni del registro di quel contenuto (tutti i modelli) si cancellano,
  perché giudicavano il vecchio ente principale.

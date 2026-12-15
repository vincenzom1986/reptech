
## 6. Monitoraggio dei modelli

Sezione riservata al RepTech Supervisor: serve a verificare la qualità dei modelli e a governarne l'aggiornamento.

### 6.1 Playground

Analisi di un singolo testo o di un file Excel, con la spiegazione del risultato: testo mascherato, motivazione, tono, parole chiave. Si usa per capire perché un contenuto è stato classificato in un certo modo.

### 6.2 Valutazione su dataset

Due schede.

- **Classificazione testi**: un giro in quattro passi su training, test e tassonomia. **Procedura**: Nuovo giro → caricare i file → avviare l'elaborazione → rivedere i casi incerti (confermare o correggere la proposta del modello) → consolidare. Al termine si scaricano i risultati e la documentazione metodologica.
- **Modello in produzione**: valutazione del modello attivo su un dataset di riferimento (golden) in Excel, con le metriche per classe.

### 6.3 Bias

Confronto delle prestazioni del modello tra gruppi di contenuti (fonte, lingua, categoria di ente), per individuare differenze sistematiche.

### 6.4 Modelli e retraining

Elenco delle versioni dei modelli, con metriche e data. Da qui si avvia il riaddestramento e si attiva una versione. I modelli linguistici usati si configurano in **Amministrazione › Modelli AI**.

## 7. Interscambio Flussi

- **Upload dizionari**: caricamento del Dizionario Enti e del Dizionario Tematico. Il file è controllato prima dell'applicazione; gli errori sono elencati riga per riga. Il nuovo dizionario vale dalla data di decorrenza prevista.
- **Download indicatori**: scarico degli indicatori calcolati, nei formati previsti, per il periodo scelto.

## 8. Amministrazione

| Voce | A cosa serve |
|---|---|
| Acquisizione dati | Caricamento degli export, mappatura guidata delle colonne, fonti automatiche, righe importate, parametri del motore (finestre di tempo per risposta, reiterazione ed esito; tipi di account che la fonte dichiara e che non sono utenti privati), elenco degli account non privati (fonte e account, categoria obbligatoria, nota; aggiunta, rimozione, caricamento da CSV con le colonne fonte, account, categoria, nota). Dopo ogni modifica serve «Ricalcola». Inserire nell'elenco solo account con ruolo pubblico o professionale |
| Utenti e ruoli | Elenco degli utenti. I ruoli degli utenti della Banca arrivano dal file dei ruoli e non si modificano a mano |
| Anagrafica e ruoli da file | Esito dei flussi giornalieri di anagrafica e ruoli; caricamento manuale di un file; tracciato dei file |
| Modelli AI | Deployment e profili dei modelli linguistici |
| Help online | Testi dell'aiuto per pagina, distinti per profilo |
| Controlli sui campi | Regole di validazione dei campi inseriti dagli utenti |
| Avvisi di manutenzione | Programmazione degli avvisi di indisponibilità e referenti da avvisare via e-mail |
| Help Desk | Numeri, orari e casella dell'Help Desk; elenco delle richieste ricevute dal form |
| Registro di sicurezza | Accessi e operazioni, con verifica dell'integrità ed esportazione |
| Conservazione dei dati | Tempi di conservazione, estrazione e cancellazione su richiesta |

### 8.1 Flussi di anagrafica e ruoli

Ogni giorno RepTech elabora due file trasmessi dalla Banca: l'anagrafica degli utenti e i ruoli.

- **Anagrafica**: crea i nuovi utenti, recepisce le variazioni, disattiva chi non è più presente (l'utente non viene cancellato, ma non può più entrare).
- **Ruoli**: assegna RepTech User o RepTech Supervisor a chi li ha nel file e li toglie a chi non li ha più.
- **Controlli**: un file non leggibile o privo dei campi obbligatori è respinto per intero. Le righe sbagliate (e-mail non valida, duplicati, ruolo sconosciuto, utente non in anagrafica) sono scartate e l'esito è «parziale». Un file che toglierebbe l'accesso o il ruolo a una quota anomala di utenti è respinto, perché probabilmente incompleto.
- **Esito**: ogni elaborazione compare nell'elenco con data, file, esito, conteggi ed errori di riga.

**Procedura in caso di esito «respinto» o «parziale»**: aprire il dettaglio, leggere gli errori, segnalare alla struttura della Banca che produce il file; dopo la correzione il file si può ricaricare a mano con **Carica un file**, usando prima **Anteprima** per vedere cosa cambierebbe.

### 8.2 Avvisi di manutenzione

**Procedura**: Amministrazione › Avvisi di manutenzione → indicare inizio, fine e testo → **Pubblica**. L'avviso compare subito a tutti gli utenti in cima alla pagina e viene inviato via e-mail ai referenti indicati. Va pubblicato almeno 24 ore prima dell'inizio: se il preavviso è inferiore l'applicazione lo segnala. Un avviso si può annullare.

### 8.3 Registro di sicurezza

Elenca accessi riusciti e falliti, blocchi, accessi negati e modifiche di configurazione. **Verifica integrità** ricalcola la catena delle impronte: se una riga fosse stata alterata, la verifica lo indica. Il registro si esporta in CSV.

### 8.4 Conservazione dei dati

Tempi di conservazione distinti per contenuti social e articoli. Prima di salvare, l'anteprima mostra quanti contenuti verrebbero cancellati. Estrazione e cancellazione su richiesta chiedono una conferma esplicita e restano nel registro.

## 9. Utenze di amministrazione del Fornitore

Le utenze locali, usate dal Fornitore per amministrare il servizio, hanno una password con queste regole: almeno {min_length} caratteri con minuscole, maiuscole, cifre e caratteri speciali; le ultime {history} password non si possono riutilizzare; cambio obbligatorio alla prima assegnazione e al massimo ogni {max_age} giorni, con avviso prima della scadenza; blocco temporaneo dopo {attempts} tentativi errati. La password non compare mai a schermo né nei log.

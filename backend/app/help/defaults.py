"""Testi predefiniti dell'help online (RNF-ACC-OBB-003), in italiano (RNF-ACC-OBB-004).

Chiave = sezione dell'interfaccia (gli stessi id della barra laterale). Pubblico:
- "tutti": visibile a ogni utente;
- "utente": solo RepTech User (ruolo member);
- "supervisor": solo RepTech Supervisor (admin/owner).
Il Supervisor può sostituire ogni testo per la propria organizzazione (tabella `help_entry`) o
ripristinare il predefinito. Formato del testo: paragrafi separati da una riga vuota; le righe che
iniziano con "- " diventano elenchi puntati.
"""
from __future__ import annotations

AUDIENCES = ("tutti", "utente", "supervisor")
AUDIENCE_LABEL = {"tutti": "Tutti gli utenti", "utente": "RepTech User", "supervisor": "RepTech Supervisor"}

SECTION_LABEL = {
    "rt-home": "Home", "rt-social": "Social e interazioni", "rt-news": "News", "rt-comp": "Comparativa",
    "rt-enti": "Enti vigilati", "rt-annual": "Vista annuale", "rt-report": "Report", "rt-support": "Assistenza", "dati": "Acquisizione dati",
    "rt-monitor": "Monitoraggio dei modelli", "rt-inter": "Interscambio Flussi", "rt-config": "Amministrazione",
    "settings": "Impostazioni", "dashboard": "Dashboard", "temi": "Temi", "ask": "Chiedi ai dati", "report": "Report (ascolto)",
}

_FILTRI = ("I filtri in alto (periodo, enti, categoria, topic, sentiment, fonte, lingua) valgono per tutta la "
           "sezione. Il periodo può essere un mese o un anno.")

DEFAULTS: dict[tuple[str, str], dict[str, str]] = {
    ("rt-home", "tutti"): {"title": "Home: sintesi", "body": (
        "La Home riassume, per il periodo scelto, i numeri principali su post degli utenti, interlocuzioni e articoli.\n\n"
        "- Le classifiche mostrano gli enti con più contenuti e con la quota più alta di contenuti negativi (solo enti con almeno 5 contenuti).\n"
        "- Il grafico delle interlocuzioni esplicite confronta, per ente, quelle con e senza risposta.\n"
        "- Un clic su un topic apre l'approfondimento: concentrazione per ente, andamento e parole chiave.\n\n" + _FILTRI)},
    ("rt-social", "tutti"): {"title": "Social media e interazioni digitali", "body": (
        "Indicatori sui post degli utenti verso gli enti e sulle interlocuzioni (post in cui l'utente manifesta un problema).\n\n"
        "- Esplicita: l'utente si rivolge all'account dell'ente; implicita: l'ente è solo nominato.\n"
        "- Più enti nello stesso contenuto: se un utente nomina più enti, ogni ente riceve il contenuto con un proprio giudizio, "
        "score, argomento, tono e interlocuzione. Nei totali di tutti gli enti il contenuto conta una volta sola per volumi, "
        "like, condivisioni e utenti; giudizi e interlocuzioni contano uno per ente. "
        "L'ente principale è il primo citato con il suo account, altrimenti il primo nominato. "
        "I post pubblicati da un ente restano solo sull'ente che li ha scritti.\n"
        "- Utente privato: l'autore di un post che non è un ente, non è tra gli account non privati indicati dal RepTech Supervisor "
        "(testate e giornalisti, aziende, istituzioni, associazioni) e che la fonte non dichiara come account non privato. "
        "I post degli account non privati restano nei totali, non nelle voci «di cui utenti privati».\n"
        "- Prima risposta: il primo post dell'account dell'ente, in ordine di tempo, tra quelli collegati al post dell'utente dai metadati della fonte "
        "(risposta diretta o stesso thread, a qualunque distanza) e quelli che citano l'utente sulla stessa fonte entro la finestra di risposta "
        "(7 giorni, se il RepTech Supervisor non l'ha modificata). Il tempo di prima risposta si misura dal post dell'utente.\n"
        "- Reiterazione: lo stesso utente (stesso account sulla stessa fonte) si rivolge di nuovo allo stesso ente entro la finestra di reiterazione dall'invio precedente (7 giorni, se il RepTech Supervisor non l'ha modificata). Il dato «di cui sullo stesso argomento» conta le reiterazioni che riprendono lo stesso ambito di tutela.\n"
        "- Esito positivo: quota delle interlocuzioni con risposta che risultano risolte entro la finestra dell'esito (14 giorni dalla risposta, se il RepTech Supervisor non l'ha modificata). "
        "Nei report, «di cui dopo che l'utente ha dovuto riscrivere» conta le interlocuzioni risolte a cui è seguita una reiterazione prima dell'esito, "
        "oppure che sono esse stesse una reiterazione sullo stesso argomento; ciascuna conta una volta.\n"
        "- Tono: come l'utente si rivolge all'ente (es. frustrazione, rabbia, ironia, minaccia di reclamo); passando il mouse sull'etichetta si vedono confidenza ed evidenze.\n"
        "- Anomalie: crescite repentine di interlocuzioni, repost o like rispetto ai mesi precedenti.\n"
        "- Post degli enti: pubblicati, esclusi i repost, inviati a utenti specifici, risposte a utenti privati, citazioni @.\n"
        "- Utenti: quanti scrivono agli enti, quanti più volte e quanti a più enti.\n\n"
        "In fondo alla pagina il lettore mostra i singoli contenuti con risposta dell'ente ed esito. "
        "Un contenuto che nomina più enti ha una scheda per ente: prima quella dell'ente scelto nel filtro, "
        "altrimenti quella dell'ente principale. L'esito c'è anche senza risposta: "
        "se lo dà un post dell'ente che dichiara la risoluzione (per esempio citando l'utente oltre la finestra di risposta), il lettore "
        "lo spiega con «Esito positivo senza risposta: risoluzione dichiarata dall'ente il <data>, oltre la finestra di risposta». "
        "Accanto al giudizio c'è lo score "
        "di sentiment e come è stato ottenuto: «dal modello», «valore atteso sulle probabilità» oppure «valore della classe». "
        "Per i post degli utenti il lettore indica anche «utente privato» oppure «account non privato» con il motivo.")},
    ("rt-news", "tutti"): {"title": "News database", "body": (
        "Articoli di stampa che citano gli enti vigilati. Sono esclusi gli articoli senza corpo o senza titolo, con titolo troppo corto, con il solo titolo (per esempio da GDELT), le rubriche di mercato (riconosciute dal titolo) e le rassegne, gli articoli con più di 4 enti senza ambiti di tutela e i duplicati. I conteggi per motivo sono nella scheda «Arricchimento RepTech».\n\n"
        "- Più enti nello stesso articolo: ogni ente nominato riceve l'articolo con un proprio giudizio, come per i post.\n"
        "- Articoli su tematiche di tutela: con almeno un ambito del Dizionario Tematico.\n"
        "- Topic generali: argomenti individuati automaticamente, senza regole prestabilite.\n"
        "- Anomalie: crescite repentine di articoli su un ente o virate del sentiment verso il negativo.")},
    ("rt-comp", "tutti"): {"title": "Comparativa social e news", "body": (
        "Confronta nel tempo i volumi e il sentiment di post e articoli. Post e articoli hanno due assi distinti "
        "perché i volumi differiscono di ordini di grandezza.")},
    ("rt-enti", "tutti"): {"title": "Enti vigilati", "body": (
        "Tabella degli enti del Dizionario Enti con post, interlocuzioni, % negativi, articoli, risposte ed esito. "
        "Le colonne si ordinano con un clic. Il nome dell'ente apre la scheda di dettaglio, da cui si scarica anche il report annuale.")},
    ("rt-annual", "tutti"): {"title": "Vista annuale", "body": (
        "Confronta, per l'anno scelto e i due precedenti, post e interlocuzioni con i dati della Banca "
        "(rapporti, reclami, esposti, ricorsi ABF), anche ogni 100.000 rapporti.\n\n"
        "- Ottile: posizione dell'ente sulle interlocuzioni ogni 100.000 rapporti (1 = meno, 8 = più), calcolata sul rango centrato: con tutti gli enti alla pari, o con un solo ente, vale 4. Per ogni anno contano gli enti del Dizionario Enti in vigore al 31/12 di quell'anno; «n.p.» indica un ente che in quell'anno non era nel perimetro.\n"
        "- Correlazione di Spearman: quanto gli enti con più interlocuzioni hanno anche più reclami, esposti o ricorsi.")},
    ("rt-report", "tutti"): {"title": "Report", "body": (
        "Quattro report, in PDF, Excel o CSV, con i filtri impostati in alto:\n\n"
        "- annuale per singolo ente vigilato;\n- tematico (tutti i fenomeni o un ambito);\n"
        "- periodico sull'andamento degli indicatori;\n- elenco degli enti per interlocuzioni e articoli negativi.")},
    ("rt-support", "tutti"): {"title": "Assistenza", "body": (
        "Da qui si chiede aiuto all'Help Desk e si scaricano i manuali utente.\n\n"
        "- Richiesta online: per ricevere supporto sull'uso o segnalare un malfunzionamento. Ogni richiesta riceve un riferimento univoco, da citare nelle comunicazioni successive.\n"
        "- Telefono: numero verde dall'Italia e numero tradizionale dall'estero, negli orari di presidio indicati.\n"
        "- Il supporto è in italiano e in inglese.\n"
        "- Manuali utente: in PDF, per il proprio profilo.")},
    ("dati", "tutti"): {"title": "Acquisizione dati", "body": (
        "Caricamento degli export (Brandwatch, Sprinklr: CSV, Excel, ZIP) con mappatura guidata delle colonne. "
        "Dopo la conferma parte l'arricchimento automatico: enti, esclusioni, sentiment, tono, topic e interlocuzioni.")},
    ("dati", "supervisor"): {"title": "Acquisizione dati — funzioni del Supervisor", "body": (
        "Il Supervisor configura anche le fonti automatiche (feed RSS delle testate, GDELT e Apify, che raccoglie post "
        "da TikTok, Instagram, Facebook, X, LinkedIn e Reddit con un attore Apify; serve il token Apify sul server) "
        "e può rilanciare l'arricchimento.\n\n"
        "- Parametri del motore: le finestre di tempo per la risposta per vicinanza, la reiterazione e l'esito "
        "(giorni interi tra 1 e 90; predefiniti 7, 7 e 14) e i tipi di account che la fonte dichiara e che non sono utenti privati "
        "(un valore per riga). Dopo una modifica i dati cambiano solo con «Ricalcola».\n"
        "- Dati da ricalcolare: l'avviso indica il motivo. «N valutazioni per ente da fare» vuol dire che alcuni contenuti "
        "nominano più enti e non tutti gli enti hanno ancora il loro giudizio; fino a «Ricalcola» quei giudizi non entrano "
        "nei numeri. Con la chiave del modello linguistico «Ricalcola» fa una chiamata per ogni valutazione e ha un costo: "
        "va avviato solo con l'assenso del responsabile.\n"
        "- Account non privati: elenco per fonte e account (testate e giornalisti, aziende, istituzioni, associazioni, altro) "
        "con categoria obbligatoria e nota; aggiunta, rimozione e caricamento da CSV (colonne fonte, account, categoria, nota). "
        "I loro post restano nei totali ma non tra gli utenti privati. Inserire solo account con ruolo pubblico o professionale. "
        "Dopo una modifica serve «Ricalcola».")},
    ("rt-monitor", "supervisor"): {"title": "Monitoraggio dei modelli", "body": (
        "- Playground: analisi di un testo o di un file Excel con spiegazione (testo mascherato, motivazione, tono, parole chiave).\n"
        "- Valutazione su dataset, scheda «Classificazione testi»: giro in 4 passi su training, test e tassonomia, "
        "con revisione dei casi incerti e consegna.\n"
        "- Valutazione su dataset, scheda «Modello in produzione»: Excel con i valori attesi (sentiment, topic, tono) "
        "→ metriche e punti della RDI.\n"
        "- Bias: effetto del nome dell'ente sul sentiment.\n"
        "- Modelli e retraining: classificare con un altro modello e attivarlo.")},
    ("rt-inter", "supervisor"): {"title": "Interscambio Flussi", "body": (
        "Caricamento dei dizionari (Enti e Tematico) con controlli, log e cestino; scarico dei file mensili degli "
        "indicatori social e news, con legenda e versioni dei modelli.")},
    ("rt-config", "supervisor"): {"title": "Amministrazione", "body": (
        "- Help online: modifica dei testi di aiuto di ogni sezione, per tutti gli utenti o per un solo ruolo; "
        "\"Ripristina\" torna al testo predefinito.\n"
        "- Controlli sui campi: valori ammessi nei campi compilati dagli utenti (obbligatorietà, minimo, massimo, "
        "formato, valori consentiti) e messaggio mostrato quando il valore non è valido.\n"
        "- Registro di sicurezza: accessi riusciti e falliti, blocchi di account, accessi negati, modifiche di "
        "utenti, ruoli e configurazioni, con filtri ed esportazione CSV. Il registro non si può modificare; "
        "\"Verifica integrità\" controlla che nessuna riga sia stata alterata o cancellata.\n"
        "- Conservazione dei dati: per quanti mesi conservare i contenuti social e le interazioni digitali e, "
        "separatamente, gli articoli di stampa (campo vuoto = per tutta la durata del contratto). Ogni giorno i "
        "contenuti più vecchi del termine vengono cancellati insieme alle analisi collegate; prima di salvare "
        "si vede quanti contenuti verrebbero cancellati. Nella stessa scheda si estraggono in CSV o si "
        "cancellano su richiesta i contenuti di un periodo, di un tipo o di un ente: la cancellazione è "
        "irreversibile e resta traccia nel registro di sicurezza.\n"
        "- Anagrafica e ruoli da file: esito dei flussi giornalieri con cui la Banca trasmette utenti e ruoli, "
        "caricamento manuale di un file con anteprima, tracciato dei file. I ruoli degli utenti della Banca non "
        "si modificano a mano.\n"
        "- Avvisi di manutenzione: l'avviso di indisponibilità compare a tutti in cima alla pagina, con data e ora "
        "di inizio e di fine, e parte via e-mail ai referenti indicati. Il preavviso previsto è di almeno 24 ore: "
        "un avviso con meno di 24 ore si pubblica comunque, ma il sistema lo segnala.\n"
        "- Help Desk: numeri, orari e casella mostrati agli utenti in «Assistenza» e richieste ricevute dal form.\n"
        "- Posta in uscita: server SMTP con cui partono inviti, reset delle password, avvisi e richieste "
        "all'Help Desk. «Usa Gmail» precompila smtp.gmail.com, porta 587, STARTTLS: per Gmail serve la verifica "
        "in due passaggi e una password per le app, e il mittente deve coincidere con l'account. La password "
        "non viene mai mostrata; \"Invia e-mail di prova\" verifica la configurazione.")},
    ("settings", "tutti"): {"title": "Impostazioni", "body": (
        "Profilo e preferenze. Il Supervisor gestisce anche membri, inviti e chiavi dei modelli linguistici dell'organizzazione.")},
    ("dashboard", "tutti"): {"title": "Dashboard", "body": "Indicatori di ascolto del progetto: volumi, sentiment, canali, temi e picchi."},
    ("temi", "tutti"): {"title": "Temi", "body": "Temi della conversazione, con andamento, sentiment e connessioni tra temi."},
    ("ask", "tutti"): {"title": "Chiedi ai dati", "body": "Domande in linguaggio naturale sui dati del progetto."},
    ("report", "tutti"): {"title": "Report", "body": "Sintesi e esportazioni del progetto di ascolto."},
}


def visible_audiences(role: str) -> tuple[str, ...]:
    return AUDIENCES if role in ("admin", "owner") else ("tutti", "utente")

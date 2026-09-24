# Linee guida di annotazione RepTech (v1)

> Documento GENERATO da `backend/app/reptech/core/guidelines.py` (sorgente unica per annotatori e prompt LLM). Non modificare a mano: modificare il modulo e rigenerare.

## Principi generali

1. Il testo è mostrato con i nomi degli intermediari mascherati: [ENTE_TARGET] è l'ente vigilato oggetto dell'analisi, [ENTE_ALTRO] qualunque altro ente. Si valuta SEMPRE la posizione espressa verso [ENTE_TARGET], non il tono generale del testo.
2. Ironia e sarcasmo si annotano secondo il significato inteso, non secondo le parole ("Complimenti [ENTE_TARGET], terzo giorno senza app, bravissimi" è negativo).
3. Un fatto negativo che coinvolge i clienti dell'ente (es. una truffa di terzi) è negativo verso l'ente solo se il testo lo indica come responsabile, inadempiente o inerte; se l'ente è solo il contesto o si attiva per tutelare i clienti, il sentiment verso l'ente è neutro o positivo.
4. Domande informative, annunci, comunicati e notizie senza giudizio sull'ente sono neutri.
5. Nel dubbio tra due classi adiacenti scegliere la meno estrema e annotarlo nel campo note.
6. Non usare conoscenze esterne sull'ente: conta solo ciò che è scritto nel testo.

## Sentiment verso l'ente (5 classi)

### fortemente negativo

Accusa esplicita di illecito o scorrettezza, danno economico concreto subito, linguaggio di forte rabbia o disprezzo, minaccia di azioni legali o richiesta di intervento di autorità (Banca d'Italia, ABF, avvocato).

Esempi:

- «[ENTE_TARGET] mi ha prelevato 800€ senza autorizzazione e nessuno risponde. Vi denuncio.»
- «Truffatori. Mi avete bloccato il conto da un mese senza motivo, ho fatto ricorso all'ABF.»
- «L'inchiesta accusa [ENTE_TARGET] di aver venduto ai clienti prodotti rischiosi nascondendo i costi.»

### negativo

Lamentela, insoddisfazione o critica senza accusa grave né danno concreto dichiarato: disservizi, attese, costi percepiti come alti, assistenza scadente.

Esempi:

- «Da due giorni l'app di [ENTE_TARGET] non funziona, che pazienza.»
- «Ho chiamato tre volte il servizio clienti e ancora nessuna risposta sul mutuo.»
- «Commissioni aumentate di nuovo, sto pensando di cambiare banca.»

### neutro

Nessun giudizio sull'ente: informazioni, domande, notizie fattuali, annunci, testi misti in cui positivo e negativo si bilanciano.

Esempi:

- «Qualcuno sa se [ENTE_TARGET] apre il sabato in via Roma?»
- «[ENTE_TARGET] ha pubblicato i risultati del terzo trimestre.»
- «Attenzione agli SMS falsi a nome di [ENTE_TARGET]: la banca ricorda di non cliccare sui link.»

### positivo

Apprezzamento, soddisfazione, ringraziamento o giudizio favorevole moderato sull'ente o su un suo servizio.

Esempi:

- «Problema con la carta risolto in giornata, grazie [ENTE_TARGET].»
- «Mi trovo bene con l'app di [ENTE_TARGET], semplice e veloce.»
- «Buona iniziativa di [ENTE_TARGET] sull'educazione finanziaria nelle scuole.»

### fortemente positivo

Entusiasmo esplicito, lode forte o raccomandazione convinta dell'ente, gratitudine marcata per un aiuto concreto.

Esempi:

- «[ENTE_TARGET] è la migliore banca che abbia mai avuto, la consiglio a tutti!»
- «Mi hanno rimborsato subito la truffa subita, personale eccezionale. Grazie di cuore [ENTE_TARGET]!»

## Interlocuzione (sì/no)

È un'interlocuzione (RF-SOCIAL-OBB-003) un post in cui l'utente manifesta un PROBLEMA o una DIFFICOLTÀ personale nei confronti di [ENTE_TARGET] (disservizio, reclamo, richiesta di aiuto su un proprio rapporto). Non sono interlocuzioni: opinioni generiche, notizie, commenti su fatti di terzi.

Sì:

- «@[ENTE_TARGET] ho chiamato al call center senza ricevere risposte.»
- «[ENTE_TARGET] mi ha bloccato la carta all'estero e non riesco a sbloccarla.»

No:

- «L'inchiesta giornalistica su [ENTE_TARGET] è molto interessante.»
- «[ENTE_TARGET] chiude 50 filiali nel 2026.»

Esplicita se l'utente si rivolge all'account dell'ente (tag/@); implicita se l'ente è solo nominato nel testo. Si deduce automaticamente dal testo originale: l'annotatore NON la marca.

## Topic

1. Topic primario = l'argomento del Dizionario Tematico su cui verte il testo (la lamentela, la domanda o la notizia principale). Uno solo.
2. Topic secondari = altri argomenti del dizionario trattati in modo non marginale (0–2).
3. "Nessuno" se nessun topic del dizionario è centrale nel testo: non forzare un topic solo perché compare una parola chiave.
4. La parola chiave è un indizio, non la regola: "non ho mai avuto truffe con loro" non è il topic truffe.
5. Nel dubbio tra due topic scegliere quello più specifico e indicarlo nelle note.

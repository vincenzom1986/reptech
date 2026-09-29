# Linee guida di annotazione RepTech (v2)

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

## Tono (solo post degli utenti)

Il tono è l'atteggiamento comunicativo ed emotivo con cui l'autore si rivolge a [ENTE_TARGET] (come lo dice), distinto dal sentiment (cosa pensa dell'ente). Si annota il tono PREVALENTE, uno solo, anche quando il sentiment è lo stesso.

### Minaccia di azione (`minaccia`)

Annuncia un'escalation: reclamo formale, esposto, ricorso ABF, avvocato, denuncia, segnalazione alla Banca d'Italia o alle associazioni, chiusura del rapporto.

Esempi:

- «Se entro domani non mi restituite i soldi faccio ricorso all'ABF.»
- «Ho già scritto all'avvocato, [ENTE_TARGET] ne risponderà.»

### Rabbia / indignazione (`rabbia`)

Collera esplicita: insulti, accuse morali, parole forti, maiuscole o punti esclamativi ripetuti.

Esempi:

- «VERGOGNA [ENTE_TARGET]!!! Siete dei ladri.»
- «Che schifo di servizio, gente senza vergogna.»

### Sarcasmo / ironia (`sarcasmo`)

Lode o ringraziamento apparente che veicola una critica: il significato inteso è l'opposto delle parole.

Esempi:

- «Complimenti [ENTE_TARGET], terzo giorno senza app. Bravissimi.»
- «Grazie tante per avermi bloccato la carta in vacanza, servizio eccellente.»

### Frustrazione / esasperazione (`frustrazione`)

Stanchezza per un problema che si ripete o si trascina: attese, solleciti senza risposta, "ancora", "per l'ennesima volta".

Esempi:

- «È la terza volta che scrivo e nessuno risponde, che pazienza.»
- «Da due settimane aspetto lo sblocco del conto, non se ne può più.»

### Preoccupazione / ansia (`preoccupazione`)

Timore per le proprie finanze o per le conseguenze di un problema (risparmi, pagamenti in scadenza, dati rubati).

Esempi:

- «Ho paura di aver perso i miei risparmi, cosa devo fare?»
- «Sono preoccupata: domani scade l'affitto e il conto è bloccato.»

### Richiesta di aiuto / informazioni (`richiesta`)

Domanda o richiesta di assistenza posta in modo collaborativo, senza carica emotiva prevalente.

Esempi:

- «Buongiorno, come posso sbloccare la carta dall'app?»
- «Qualcuno sa se [ENTE_TARGET] apre il sabato?»

### Apprezzamento / gratitudine (`apprezzamento`)

Ringraziamento sincero, elogio, soddisfazione per un servizio o un aiuto.

Esempi:

- «Problema risolto in giornata, grazie davvero!»
- «Personale gentilissimo in filiale, bravi.»

### Neutro / informativo (`neutro`)

Nessun atteggiamento emotivo riconoscibile: informazioni, constatazioni, notizie.

Esempi:

- «[ENTE_TARGET] ha aggiornato l'app alla versione 5.»

# RepTech — analisi del tono (RF-SOCIAL-QUAL-001, migliorativo qualitativo)

Branch `claude/relaxed-mendel-1myn3z`, PR vincenzom1986/research-insight#1. Metodologia:
`docs/reptech/tono-metodologia.md`; misura sul set di sviluppo: `docs/reptech/tono-validazione-sviluppo.md`.

Il requisito valuta (1) metodologia chiara con definizione di "tono", (2) evidenze di validazione con
metriche e ambito di test, (3) tracciabilità: elementi testuali rilevanti e livello di confidenza.

## Task

1. **Sorgente unica** `core/tone.py`: definizione, 8 toni con esempi, regole pesate (lessicali +
   tipografiche, sarcasmo solo con contesto negativo), confidenza, verifica della citazione LLM,
   affinamento del sentiment, metriche (`evaluate_tone`: accuratezza, macro-F1, P/R/F1 per tono,
   calibrazione per fascia di confidenza).
2. **Linee guida v2 + prompt v2**: sezione Tono per annotatori e LLM (stessa definizione); l'LLM dà
   tono + citazione + confidenza nella stessa chiamata del sentiment (nessun costo aggiuntivo).
3. **Pipeline**: tono e affinamento su ogni post classificato e nel registro modelli; ricalcolo a
   regole su tutto lo storico a ogni esecuzione (tono LLM conservato); migrazione `w3a4b5c6d7e8`.
4. **Esposizione**: Social (tono di post e interlocuzioni), lettore contenuti, playground/batch,
   file indicatori, report.
5. **Validazione**: set di sviluppo (64 frasi) + report generato allineato da test; golden set con
   colonna tono (fogli annotatori, κ tra annotatori, `tono_atteso`) e valutazione da Monitoraggio con
   contributo del tono al sentiment (con/senza affinamento).

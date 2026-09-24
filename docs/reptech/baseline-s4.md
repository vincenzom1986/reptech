# Report baseline S4 — distanza dalla soglia RDI

> Da compilare a fine settimana 4 con `python -m reptech_ml.cli eval rdi …` sul golden **test**
> (mai sul tune). Stato: **template — nessun dato reale ancora disponibile.**

## Punti per requisito (golden test interno)

| Requisito | Misura | Valore | Punti | IC95 |
|---|---|---|---|---|
| QUAN-001 sentiment (baseline LLM) | Precision neg | | | |
| | Recall neg | | | |
| | Macro-F1 (weighted tra parentesi) | | | |
| QUAN-002 topic non supervisionato (BERTopic default) | Coherence (C_v / NPMI, mappatura provvisoria) | | | |
| | Diversity | | | |
| QUAN-003 topic con dizionario (regole) | Misclassification | | | |
| | Unclassified (tra parentesi: variante con classe "altro") | | | |
| **Totale** | | | **/30** | soglia 6 · target interno 9 |

## Qualità dei dati

- Corpus: righe lette / tenute, esclusioni per regola (output di `corpus build`).
- Distillazione: testi etichettati, accordo pieno tra i due LLM, coda di revisione; costo e tempo.
- Golden: κ quadratico sentiment, κ topic, κ interlocuzione; n. disaccordi adjudicati.

## Prestazioni

- Tempo per 10k testi (baseline) e proiezione su CPU Aruba (target ≤ 10 min, spec §3.6).
- Fallback del backend LLM (testi senza risposta valida).

## Gap analysis → priorità S4–S7

Per ogni misura sotto i 6 punti: causa probabile (dalle matrici di confusione e dal foglio
"Errori" dei report) e leva prevista (encoder ordinale, taratura BERTopic/MMR, stadi 2–3 del
topic con dizionario, taratura soglie sul tune).

## Note sui dati sintetici

Lo smoke su 600 testi sintetici (BERTopic con embedding TF-IDF+SVD locali, perché l'ambiente di
sviluppo non raggiunge huggingface.co) ha dato 16 topic, diversity 62,5%, C_v 0,50 → 2/10 punti.
Il numero **non è indicativo**: i testi sintetici sono generati da pochi template; serve solo a
provare che il percorso BERTopic → harness → punti funziona.

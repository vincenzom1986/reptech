# Tono — misura sul set di sviluppo

> Documento GENERATO da `ml/reptech_ml/tone_eval.py` (regole `tone-rules@v1`). Non modificare a mano: `cd ml && python -m reptech_ml.tone_eval > ../docs/reptech/tono-validazione-sviluppo.md`.

Set: `ml/data/tone/tone_devset.jsonl`, 64 frasi scritte a mano (8 per tono, con casi difficili: ironia senza marcatori, negazioni, toni misti). **Non è una validazione indipendente** — le frasi sono state scritte da chi ha scritto le regole — ma documenta il comportamento del metodo; la validazione si fa sul golden set annotato (colonna `tono`) da Monitoraggio modelli → Valutazione, con lo stesso calcolo.

## Tono (regole)

- Accuratezza: **87,5%** (IC 95% bootstrap 78,1–95,3%)
- Macro-F1 sui toni: **87,8%**

Storia: prima misura (regole appena scritte) 84,4% di accuratezza e 85,2% di macro-F1. Dopo quella misura sono stati corretti SOLO due difetti di implementazione emersi dagli errori, cioè flessioni non coperte ("ottima": la regola aveva solo "ottimo"; "esasperante": il confine di parola bloccava la radice). Le altre regole non sono state adattate al set: gli errori restanti sono il limite reale del metodo a regole.

| Tono | Supporto | Precision | Recall | F1 |
|---|---:|---:|---:|---:|
| Minaccia di azione | 8 | 100,0 | 87,5 | 93,3 |
| Rabbia / indignazione | 8 | 100,0 | 87,5 | 93,3 |
| Sarcasmo / ironia | 8 | 100,0 | 62,5 | 76,9 |
| Frustrazione / esasperazione | 8 | 87,5 | 87,5 | 87,5 |
| Preoccupazione / ansia | 8 | 87,5 | 87,5 | 87,5 |
| Richiesta di aiuto / informazioni | 8 | 88,9 | 100,0 | 94,1 |
| Apprezzamento / gratitudine | 8 | 100,0 | 100,0 | 100,0 |
| Neutro / informativo | 8 | 58,3 | 87,5 | 70,0 |

### Calibrazione della confidenza

Una confidenza alta deve corrispondere a un'accuratezza alta.

| Confidenza | Testi | Accuratezza |
|---|---:|---:|
| 0,0–0,5 | 1 | 100,0% |
| 0,5–0,7 | 40 | 80,0% |
| 0,7–0,8 | 13 | 100,0% |
| 0,8–1,0 | 10 | 100,0% |

## Contributo del tono alla sentiment analysis (classificatore lessicale di ripiego)

La regola "sarcasmo su sentiment neutro → negativo" è stata aggiunta dopo lo smoke sui dati dimostrativi ("grazie tante per le nuove commissioni" restava neutro), non per migliorare questo set.

- Macro-F1 sentiment: 57,0% senza tono → **62,3%** con tono
- Recall sui negativi: 32,4% → **40,5%**
- Testi il cui sentiment è cambiato: 4 (di cui corretti dopo il cambio: 4)

## Errori (per l'analisi qualitativa)

| Id | Atteso | Previsto | Conf. | Testo |
|---|---|---|---:|---|
| T005 | minaccia | neutro | 0,5 | Sto valutando di passare a un'altra banca, @[ENTE_TARGET] fatemi sapere entro oggi. |
| T015 | rabbia | neutro | 0,5 | Mi fate proprio arrabbiare, @[ENTE_TARGET], gente senza rispetto per i clienti. |
| T021 | sarcasmo | neutro | 0,5 | Che bello pagare commissioni nuove ogni mese, @[ENTE_TARGET] siete generosi. |
| T023 | sarcasmo | neutro | 0,5 | Fantastica l'app nuova di [ENTE_TARGET]: non si riesce più a fare un bonifico 🙃 |
| T024 | sarcasmo | frustrazione | 0,7 | Adoro quando @[ENTE_TARGET] mi chiede per la quinta volta gli stessi documenti. |
| T030 | frustrazione | neutro | 0,5 | Chiamo il numero di [ENTE_TARGET] da stamattina, sempre occupato. |
| T038 | preoccupazione | richiesta | 0,5 | Con la fusione di [ENTE_TARGET] che fine faranno i nostri conti? |
| T062 | neutro | preoccupazione | 0,6 | Uso [ENTE_TARGET] per lo stipendio e [ENTE_ALTRO] per i risparmi. |

# Sessione di valutazione del tool

**Obiettivo:** usare Research.Insight come lo userebbe un cliente, dall'import al report, e segnare cosa ferma, cosa manca e cosa si toglierebbe. Il risultato decide le priorità successive (billing, Fonti, altro).

**Durata:** circa un'ora. **Chi:** Vincenzo usa il tool; chi osserva annota nella scheda qui sotto, senza correggere nulla durante la sessione.

## Preparazione (5 minuti)

- App su http://localhost:5200, Docker attivo, precalcolo finito (nei log: `warmer: progetto N completato`).
- Un export vero e recente (Brandwatch, Sprinklr o Apify) di un monitoraggio che conosci bene, così puoi giudicare se i risultati sono sensati.
- Un progetto nuovo e vuoto, creato per la sessione.

## Copione

| # | Passo | Domanda da farsi | Cosa si annota |
|---|---|---|---|
| 1 | **Import**: carica il file in Dati e conferma la mappatura | Capisco cosa chiede il wizard? Le colonne giuste sono già riconosciute? | tempo, dubbi, errori, colonne sbagliate |
| 2 | **Qualità dati**: guarda Dati, sorgente riconosciuta, righe, spam/duplicati | I numeri tornano con quello che so del file? | differenze rispetto all'atteso |
| 3 | **Dashboard**: senza aiuto, rispondi a tre domande del tuo lavoro: «di cosa si parla», «chi pesa», «cosa è cambiato» | Trovo le risposte da solo? Dove mi fermo? | per ogni domanda: trovata sì/no, in quanto tempo, dove |
| 4 | **Picchi e indici**: apri un picco e la data di un indice | La spiegazione (post, tema) è credibile? | credibilità, cosa manca |
| 5 | **Temi**: genera i temi | I temi hanno senso per questo monitoraggio? Ce ne sono di inutili o doppi? | temi buoni / inutili / mancanti |
| 6 | **Brand**: aggiungi un brand tracciato e filtra | Il filtro è credibile? Il confronto tra brand è utile? | cosa non torna |
| 7 | **Chiedi ai dati**: fai due domande vere | Le risposte sono corrette e citano i dati? | risposte giuste/sbagliate |
| 8 | **Report**: esporta il PPTX e guardalo come lo manderesti a un cliente | Lo manderei così? Cosa cambierei? | slide da togliere, da aggiungere, da correggere |

## Scheda delle osservazioni (da compilare durante la sessione)

### Cosa mi ha fermato
-

### Cosa manca per il lavoro di tutti i giorni
-

### Cosa toglierei
-

### Cosa ha funzionato bene
-

## Dopo la sessione

1. Raggruppare le osservazioni in: errori, cose poco chiare, funzioni mancanti, cose da togliere.
2. Per ognuna: gravità (blocca il lavoro / rallenta / fastidio) e costo stimato.
3. Aggiornare il backlog in `docs/prodotto/10-passaggio-di-consegne.md` §6 e decidere il prossimo lavoro.

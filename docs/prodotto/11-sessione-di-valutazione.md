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
- **Import lento (Brandwatch via API, 2026-10-24).** Una sincronizzazione di ~13.600 mention (1-20 ottobre) ha tenuto il browser in attesa **106 secondi** (`POST /sources/brandwatch/pull`, la risposta arriva solo a lavoro finito). La richiesta fa in fila: scarico a pagine da Brandwatch (5.000 per pagina), inserimento, ricalcolo duplicati, assegnazione temi, assegnazione brand, ricostruzione degli aggregati giornalieri e accodamento del precalcolo. Non c'è barra di avanzamento: l'utente non sa se sta lavorando o è bloccato. *Da misurare: quanto pesa lo scarico da Brandwatch rispetto ai passaggi nostri (servono log di durata per fase).*
- **I widget non sono cliccabili.** In tutta la Dashboard gli unici clic sono "apri/chiudi" e il drill-down degli indici e dei picchi. Canali, autori, influencer, domini, tipi di media, parole della word cloud, entità, barre del sentiment: non portano a nessun elenco di post e non filtrano le altre sezioni. Manca il comportamento che un utente di un cruscotto si aspetta: clic su un elemento → filtro/dettaglio ("clicco Instagram e vedo solo Instagram", "clicco un autore e vedo i suoi post").
- **I temi non si capiscono.** La scheda di un tema mostra nome, descrizione, volume, barra del sentiment e "Mostra conversazioni", ma **non dice come è stato costruito**: mancano le parole chiave che lo definiscono, esempi di post a colpo d'occhio, quota sul totale, quante mention appartengono a più temi, quante restano fuori. Il raggruppamento resta una scatola chiusa, anche se per l'analista è il cuore del lavoro.

### Cosa manca per il lavoro di tutti i giorni
- Navigazione dal dato al dettaglio: ogni widget dovrebbe aprire i post che lo compongono.
- Spiegabilità dei temi: parole chiave, esempi, quota sul totale, sovrapposizioni e non classificati, in vista.
- Un import con avanzamento visibile (e idealmente in background).

### Cosa toglierei
-

### Cosa ha funzionato bene
-

## Rilevato dal collaudo dopo le correzioni (2026-10-24, progetto 50, 77k mention)

| Cosa | Misura | Lettura |
|---|---|---|
| Parità widget ↔ cassetto | canale WEB 72.172 = 72.172; negativi 9.690 = 9.690 | ✅ i totali coincidono |
| Clic su una parola (word cloud, hashtag, menzioni) | `q=dogane` → **5,6 s** per aprire il cassetto (37.830 post) | ⚠️ lento: la ricerca per sottostringa legge tutti i testi (353 MB) e li ordina. Si risolve con un indice di ricerca testuale in Postgres (stessa famiglia dello spike `2026-10-25-textsearch-postgres-spike.md`, che renderebbe la Fase B più utile di quanto stimato) |
| Temi: sovrapposizione | **84,8% delle mention appartiene a più di un tema**; il 90,5% dei post del tema «Gioco d'azzardo online» è anche in «Innovazione tecnologica» | ⚠️ qualità: ora che si vede, i temi non sono gruppi distinti ma etichette sovrapposte (assegnazione multi-etichetta per parola chiave). Prima era invisibile; è la vera risposta a «non si capisce quali sono i temi e come sono clusterizzati» |
| Temi: parole scartate | `generic_keywords_dropped` vuoto | atteso: la tassonomia attuale è stata generata prima che il campo venisse salvato; si popola alla prossima generazione |

## Controllo automatico del layout (2026-10-24)

Dopo l'osservazione «la navigazione non è chiara e i testi sembrano sovrapposti» è stato scritto `scripts/layout_audit.py`: per ogni sezione e larghezza (1440, 1280, 1024, 800 px) apre l'app con Playwright, misura sovrapposizioni tra testi, testi tagliati senza puntini e scroll orizzontale, salva uno screenshot e un report JSON; esce con errore se supera la soglia. Credenziali solo come variabili d'ambiente (`LAYOUT_EMAIL`, `LAYOUT_PASSWORD`, `LAYOUT_PROJECT`).

| Difetto | Dove | Correzione |
|---|---|---|
| Nomi dei temi sovrapposti | Temi, grafico a bolle (difetto introdotto dalle etichette aggiunte lo stesso giorno) | ogni nome prova sopra e poi sotto la bolla e si salta se urterebbe un altro; asse del sentiment adattato ai dati (`lib/bubbleLabels.ts`, 13 test) |
| «min» sopra il numero dell'asse | Dashboard, grafico del volume, quando la settimana più bassa è la prima | etichetta a destra sul primo punto, a sinistra sull'ultimo (`extremeLabelPosition`, 4 test) |

**Taratura dello strumento:** il primo passaggio segnalava 461 sovrapposizioni, quasi tutte **falsi positivi** (celle accorciate con «…», testi riservati ai lettori di schermo, righe fuori dal contenitore che scorre) e va ritarato prima di fidarsi. Dopo la taratura e l'attesa che la pagina smetta di cambiare: **0 sovrapposizioni su 36 combinazioni** (6 pagine × 3 larghezze × 2 progetti).

**Limiti dichiarati:** misura geometria dei testi, non giudica la chiarezza della navigazione né i colori; le pagine con pannelli dietro a un bottone («Mostra») sono misurate chiuse; «Impostazioni» a 1440 px risulta con meno testi misurati delle altre larghezze (caricamento tardivo). La navigazione resta da valutare con `uxaudit` e con una conversazione sui compiti più frequenti.

## Dopo la sessione

1. Raggruppare le osservazioni in: errori, cose poco chiare, funzioni mancanti, cose da togliere.
2. Per ognuna: gravità (blocca il lavoro / rallenta / fastidio) e costo stimato.
3. Aggiornare il backlog in `docs/prodotto/10-passaggio-di-consegne.md` §6 e decidere il prossimo lavoro.

# Analisi del tono — metodologia (RF-SOCIAL-QUAL-001)

Il requisito valuta tre elementi: (1) chiarezza e trasparenza della metodologia, inclusa la
definizione di *tono*; (2) evidenze di validazione e affidabilità, con metriche quantitative e ambito
di test; (3) tracciabilità ed esplicabilità dei risultati, con gli elementi testuali rilevanti e il
livello di confidenza. Questo documento li copre nell'ordine. Sorgente unica nel codice:
`backend/app/reptech/core/tone.py`.

## 1. Definizione e tassonomia

**Tono** = atteggiamento comunicativo ed emotivo con cui l'autore si rivolge all'ente (*come* lo
dice), distinto dal **sentiment** (*cosa* pensa dell'ente). Due post entrambi "negativi" possono
avere toni diversi, che segnalano rischi diversi per la vigilanza di tutela: chi chiede aiuto, chi è
esasperato da un problema che si trascina, chi è arrabbiato, chi annuncia un reclamo o un ricorso.

Si annota il tono **prevalente** (uno solo) dei post degli **utenti** verso l'ente. Gli articoli di
stampa e i post degli enti non hanno tono.

| Id | Tono | Definizione |
|---|---|---|
| `minaccia` | Minaccia di azione | Annuncia un'escalation: reclamo formale, esposto, ricorso ABF, avvocato, denuncia, Banca d'Italia, associazioni, chiusura del rapporto. |
| `rabbia` | Rabbia / indignazione | Collera esplicita: insulti, accuse morali, parole forti, maiuscole o punti esclamativi ripetuti. |
| `sarcasmo` | Sarcasmo / ironia | Lode o ringraziamento apparente che veicola una critica. |
| `frustrazione` | Frustrazione / esasperazione | Stanchezza per un problema che si ripete o si trascina (attese, solleciti senza risposta). |
| `preoccupazione` | Preoccupazione / ansia | Timore per le proprie finanze o le conseguenze di un problema. |
| `richiesta` | Richiesta di aiuto / informazioni | Domanda o richiesta di assistenza collaborativa, senza carica emotiva prevalente. |
| `apprezzamento` | Apprezzamento / gratitudine | Ringraziamento sincero, elogio, soddisfazione. |
| `neutro` | Neutro / informativo | Nessun atteggiamento emotivo riconoscibile. |

Definizioni ed esempi completi sono nelle **linee guida di annotazione** (sezione "Tono",
`docs/reptech/linee-guida-annotazione.md`, generate dal codice): le stesse righe entrano nel prompt
del modello LLM e nei fogli degli annotatori del golden set. Persone e modello etichettano quindi la
stessa cosa, e il golden set misura anche il tono.

## 2. Metodo

Il tono si calcola sul testo **mascherato** verso l'ente (`[ENTE_TARGET]`), come il sentiment. Ci sono due
percorsi, con la stessa uscita (tono, confidenza da 0 a 1, evidenze testuali):

**Regole** (`tone-rules@v1`, deterministiche, sempre disponibili, senza costi):
- indizi lessicali pesati per tono (es. "vi denuncio", "ricorso all'ABF" → minaccia; "vergogna",
  "ladri" → rabbia; "per l'ennesima volta", "nessuno risponde" → frustrazione);
- indizi tipografici: parole in MAIUSCOLO (escluse le maschere) e "!!" rafforzano rabbia, frustrazione
  e minaccia;
- sarcasmo: un segnale di lode apparente ("complimenti", "grazie tante", "ma bravi", 👏, 🙃) conta
  **solo** se nello stesso testo c'è un contesto negativo ("bloccato", "senza app", "ancora",
  "nessuna risposta"…), e in quel caso annulla l'apprezzamento;
- tono prevalente = punteggio massimo (a parità vince il tono più critico per la tutela, nell'ordine
  della tabella);
- **confidenza** = min(0,95; 0,45 + 0,15 · min(punteggio del tono vincente; 3)) × punteggio del
  vincente / somma dei punteggi di tutti i toni. Cresce con la forza degli indizi e diminuisce quando
  più toni sono in gara. Senza indizi: neutro con confidenza 0,5.

**LLM** (quando l'organizzazione ha una chiave: stessa chiamata del sentiment, **nessun costo
aggiuntivo**; prompt `v2`): il modello restituisce tono, citazione letterale e confidenza dichiarata.
La citazione viene **verificata** sul testo: se non compare, è scartata e la confidenza dimezzata. Se
il tono proposto non è valido, si usa il risultato delle regole.

**Affinamento del sentiment** (il requisito: "contribuendo all'affinamento della sentiment analysis").
Due regole dichiarate, applicate a ogni contenuto e tracciate per riga:
- **sarcasmo** con sentiment positivo, oppure neutro con confidenza ≥ 0,6 → **negativo** (lode
  apparente, critica reale: le linee guida chiedono di annotare l'ironia secondo il significato inteso);
- **rabbia** o **minaccia** con confidenza ≥ 0,6 su un sentiment "negativo" → **"fortemente
  negativo"**, coerente con la definizione della classe nelle linee guida (linguaggio di forte rabbia,
  minaccia di azioni).

Il sentiment originale resta salvato (`sentiment_refined_from`) e la motivazione riporta
"affinato dal tono: …". Il contributo si misura in valutazione, con e senza affinamento (§3).

## 3. Validazione

**Set di sviluppo** (`ml/data/tone/tone_devset.jsonl`: 64 frasi scritte a mano, 8 per tono, con casi
difficili). I risultati sono nel report generato `docs/reptech/tono-validazione-sviluppo.md`, che un
test mantiene allineato alle regole: cambiando le regole il report va rigenerato, altrimenti la CI
fallisce. Il report contiene accuratezza con intervallo di confidenza bootstrap, macro-F1,
precision/recall/F1 per tono, calibrazione della confidenza, effetto dell'affinamento sul sentiment ed
elenco degli errori. Il set di sviluppo **non** è una validazione indipendente e il report lo dichiara.

**Validazione sul golden set.** Il tono è una colonna facoltativa dei fogli degli annotatori. I menu a
tendina contengono gli 8 toni e le linee guida sono incluse nel file. Le misure sono:
- **accordo tra annotatori**: accuratezza e κ di Cohen sul tono, con i disaccordi mandati
  all'adjudicazione insieme a sentiment e topic;
- **qualità del modello**: da *Monitoraggio modelli → Valutazione* si carica un Excel con le colonne
  `testo`, `sentiment` e `tono` (il file `tono_atteso` del golden set è già in questo formato). Il
  sistema calcola:
  - accuratezza, macro-F1 e P/R/F1 per tono;
  - calibrazione della confidenza (accuratezza per fascia 0–0,5 / 0,5–0,7 / 0,7–0,85 / 0,85–1);
  - contributo del tono al sentiment: macro-F1, precision e recall sui negativi senza e con
    l'affinamento, e numero di testi corretti.

  Il file scaricato riporta, riga per riga, tono atteso e previsto, confidenza ed evidenze.

## 4. Tracciabilità ed esplicabilità

Per ogni post: **tono**, **confidenza**, **evidenze** (frammenti del testo che hanno determinato il
tono, oppure la citazione verificata dell'LLM), **fonte** (versione delle regole o modello LLM) ed
eventuale **sentiment prima dell'affinamento**. Questi dati sono visibili:
- nel **lettore dei contenuti**: etichetta del tono; passando il mouse, confidenza, evidenze e fonte;
- nel **playground** di Monitoraggio: analisi "Tono" o "Tutte", con le evidenze evidenziate;
- nel **batch Excel**: colonne tono, confidenza, evidenze e fonte;
- nella **dashboard Social**: ripartizione per tono dei post e delle interlocuzioni, con score medio e
  % di negativi per tono;
- nel **file indicatori social**: tono prevalente delle interlocuzioni per ente;
- nei **report** annuale per ente e periodico;
- nel **registro modelli**: ogni versione conserva le proprie predizioni di tono, che seguono il
  modello quando lo si attiva.

## 5. Limiti

- Le regole riconoscono il tono dagli indizi espliciti. L'ironia senza marcatori ("Adoro quando mi
  chiedete per la quinta volta…") e il lessico non coperto sfuggono: sono gli errori elencati nel
  report di sviluppo. Il percorso LLM serve proprio a questi casi.
- Si annota il tono prevalente: nei testi misti la confidenza è più bassa, e la calibrazione permette
  di filtrare i casi incerti.
- Il tono non è un giudizio sulla persona: descrive il testo, come il sentiment.

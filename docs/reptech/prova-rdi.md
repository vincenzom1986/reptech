# Prova RDI — runbook

Prova Banca d'Italia del 17/12/2026: un'ora sul Portale Gare. Training set (300), dataset di test (600) e
TASSONOMIA JSON arrivano solo quel giorno. Si consegnano tre CSV più la documentazione metodologica.

Il motore è `backend/app/reptech/core/rdi/` (lo stesso per applicazione e CLI). Tutto è parametrico:
formati, nomi delle colonne e dei campi della tassonomia si riconoscono da soli e si possono forzare.

## Cosa produce

| File | Contenuto |
|---|---|
| `predizioni_classificazione.csv` | `id;sentiment;topic` (task 1 e 2) |
| `assegnazioni_topic_modeling.csv` | `id;topic_id` (task 3, `-1` = outlier) |
| `descrizione_topic_modeling.csv` | `topic_id;nome_topic;parole_chiave` |
| `metodologia.md` | documentazione §6.4, generata da ciò che è stato fatto davvero |
| `report.json` | scelte, metriche in validazione incrociata, controlli §7, registro |

I CSV sono UTF-8 senza BOM, `;`, ogni campo tra doppi apici, `|` tra topic e parole chiave, `""` per
nessun topic. Il validatore del §7 li rilegge dal disco a fine esecuzione.

## Configurazione LLM (Azure AI Foundry)

Variabili d'ambiente (mai nel repo):

| Variabile | Per |
|---|---|
| `AZURE_API_KEY`, `AZURE_API_BASE`, `AZURE_API_VERSION` | modelli OpenAI su Azure → `azure/<deployment>` |
| `AZURE_AI_API_KEY`, `AZURE_AI_API_BASE` | altri modelli Foundry → `azure_ai/<modello>` |
| `AZURE_MODELS` | deployment disponibili nell'app, es. `azure/gpt-4.1,azure/gpt-4.1-mini` |

Prova della chiave: Impostazioni → chiavi LLM → «Prova», oppure un `run` con `--llm-model`.

## Comandi

Da `ml/`, con l'ambiente che ha `ml/requirements-train.txt`:

```bash
export HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false      # modello di embedding già in cache

python -m reptech_ml.rdi run --train <training> --test <test> --taxonomy <tassonomia.json> \
  --out <cartella> --llm-model azure/<deployment>

python -m reptech_ml.rdi validate --out <cartella> --test <test> --taxonomy <tassonomia.json>
```

Opzioni: `--sentiment-engine/--topic-engine auto|local|llm` (default `auto`: vince chi ha più punti in
validazione incrociata), `--no-embedding` (solo TF-IDF + NMF, nessun modello da caricare),
`--unclassified-mode gold_positive|literal`.

Prove interne: `python -m reptech_ml.rdi_kit --out <dir> --variant A|B|C` (kit finti, formati diversi),
`python -m reptech_ml.rdi_devset --model azure/<deployment> --taxonomy <json> --out <dir>` (set realistico
generato da LLM), `python -m reptech_ml.rdi score --out <dir> --golden <golden> --taxonomy <json>`.

## Scala dei ripieghi

1. **Normale:** embedding + motori locali + LLM in gara, nomi dei topic dall'LLM.
2. **LLM giù o lento:** `--sentiment-engine local --topic-engine local` (o automatico: se l'LLM fallisce il
   task resta sul locale, i post senza risposta prendono la predizione locale).
3. **Modello di embedding non caricabile:** `--no-embedding` (TF-IDF; topic modeling con NMF).
4. **Un task si rompe:** gli altri file escono comunque; il task rotto usa il ripiego dichiarato nel report
   (classe più frequente / nessun topic / tutti `-1`) e il comando termina con codice 1.

## Scaletta dell'ora

| Minuti | Azione |
|---|---|
| 0-5 | Scaricare i tre file dal portale; anteprima: colonne e tassonomia riconosciute? |
| 5-20 | `run` con LLM (≈ 5-10 min); in parallelo, `run` solo locale in un'altra cartella come riserva |
| 20-30 | `validate`; controllo a campione di 10 righe; lettura di `metodologia.md` |
| 30-45 | Caricamento sul portale, firma digitale dove richiesta, «Trasmetti Risposta» |
| 45-60 | Margine |

## Punti aperti

- **Unclassified Rate:** non è detto se si calcola su tutti i post o solo su quelli con topic nel golden.
  Sui kit vale circa 2 punti sul task 2. Default `gold_positive`; `report.json` riporta entrambe le varianti.
- **Coherence:** la formula della Banca non è nota; si stima con C_v (o NPMI) e una mappatura provvisoria
  in percentuale.

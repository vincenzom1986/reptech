# ml/ — motore AI RepTech (training e valutazione offline)

Pacchetto `reptech_ml`: strumenti **offline** per costruire corpus, etichette, golden set e per
misurare i modelli sulle metriche della RDI (gara Banca d'Italia G001/26). Non entra
nell'immagine di produzione; dipende dal backend (`app.*`) in sola lettura, mai il contrario.

- Spec: `docs/superpowers/specs/2026-09-24-reptech-motore-ai-rdi-design.md`
- Piano: `docs/superpowers/plans/2026-09-24-reptech-motore-ai-rdi-s1-4.md`

## Setup e test

```bash
pip install -r ml/requirements-core.txt          # nucleo (come CI)
pip install -r ml/requirements-train.txt         # opzionale: BERTopic, gensim (C_v), sklearn
cd ml && python -m pytest -q
```

## Dati

Mai dati reali in git: `ml/data/raw|corpus|labels/`, `ml/runs/` e `golden/` sono ignorati.
In git solo codice, dizionari proxy, prompt, linee guida e fixture sintetiche.

## Pipeline (settimane 1–4)

Tutti i comandi da `ml/`: `python -m reptech_ml.cli <gruppo> <comando>`. Il backend (`app.*`) è
reso importabile automaticamente. Serve `REPTECH_PSEUDO_SALT` (segreto, NON in git) per
pseudonimizzare gli autori.

```bash
# 0. (opzionale) prova a secco con dati sintetici — MAI per addestrare o valutare
python -c "from reptech_ml.synthetic import synthetic_export as s; from reptech_ml.dictionaries import *; \
  s('data/raw/sintetico.csv', load_entities('data/dizionario_enti_proxy.json'), load_topics('data/dizionario_tematico_proxy.json'), 2000)"

# 1. corpus: export.csv dei progetti research-insight → JSONL pulito e pseudonimizzato
python -m reptech_ml.cli corpus build --dict-enti data/dizionario_enti_proxy.json \
  --in 'data/raw/*.csv' --out data/corpus/corpus.jsonl --sample 40000

# 2. distillazione (dopo il parere legale N1): due LLM indipendenti, riprendibile
python -m reptech_ml.cli label distill --corpus data/corpus/corpus.jsonl \
  --dict-tematico data/dizionario_tematico_proxy.json --labelers <modello_a>,<modello_b> --limit 500
python -m reptech_ml.cli label merge --a data/labels/<a>__v1.jsonl --b data/labels/<b>__v1.jsonl \
  --out data/labels/train.jsonl --review data/labels/review.txt

# 3. golden set (annotatori N2)
python -m reptech_ml.cli golden sample --corpus data/corpus/corpus.jsonl --distilled data/labels/train.jsonl \
  --n 1500 --out ../golden/sample.jsonl
python -m reptech_ml.cli golden sheets --sample ../golden/sample.jsonl --annotators anna,bruno \
  --dict-tematico data/dizionario_tematico_proxy.json --out-dir ../golden
python -m reptech_ml.cli golden agreement --a ../golden/annotazione_anna.xlsx --b ../golden/annotazione_bruno.xlsx \
  --dict-tematico data/dizionario_tematico_proxy.json          # obiettivo: κ quadratico sentiment ≥ 0.70
python -m reptech_ml.cli golden adjudicate … --sample ../golden/sample.jsonl --out ../golden/adjudicazione.xlsx
python -m reptech_ml.cli golden finalize … --adjudicated ../golden/adjudicazione.xlsx --out-dir ../golden

# 4. baseline e simulazione RDI sul golden test
python -m reptech_ml.cli eval rdi --golden ../golden/test.xlsx --out-dir runs/baseline-s4 \
  --sentiment llm:<modello> --topic-rules rules --topic-unsup bertopic \
  --dict-tematico data/dizionario_tematico_proxy.json

# playground batch su un file qualsiasi (colonna 1 = testo)
python -m reptech_ml.cli eval run --task sentiment --model llm:<modello> in.xlsx out.xlsx
```

**Attenzione — i training set devono escludere gli uid del golden** (`golden/sample.jsonl`):
il golden si campiona prima, l'addestramento (S4–S7) li scarta.

## Demo RepTech

`python -m reptech_ml.demo_seed --url … --email … --reset` prepara (o ricrea) il progetto
dimostrativo su un'istanza in esecuzione: dizionari demo, export sintetico, arricchimento.
Password da `REPTECH_DEMO_PASSWORD`. Istruzioni complete e copione: `docs/reptech/demo.md`.

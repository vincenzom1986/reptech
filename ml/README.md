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

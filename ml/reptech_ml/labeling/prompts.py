"""Prompt di distillazione, versionati. Cambiare il testo ⇒ incrementare PROMPT_VERSION:
le etichette sono append-only per versione e non vanno mai sovrascritte.

Le definizioni arrivano da `reptech_ml.guidelines` (sorgente unica con gli annotatori umani).
"""
from __future__ import annotations

import json

from reptech_ml import guidelines as g
from reptech_ml.dictionaries import Topic
from reptech_ml.labels import SENTIMENT_CLASSES

PROMPT_VERSION = "v1"
MAX_TEXT_CHARS = 1500


def system_prompt(topics: list[Topic]) -> str:
    classes = "\n".join(f"- \"{c}\": {g.SENTIMENT_DEFINITIONS[c]['definizione']}" for c in SENTIMENT_CLASSES)
    principles = "\n".join(f"- {p}" for p in g.GENERAL_PRINCIPLES)
    topic_rules = "\n".join(f"- {r}" for r in g.TOPIC_RULES)
    topic_list = "\n".join(f"- {t.id}: {t.name} — {t.description}" for t in topics)
    return (
        "Sei un analista della vigilanza di tutela della clientela bancaria. Annoti testi italiani "
        "(post social, recensioni, articoli) che riguardano intermediari finanziari.\n\n"
        f"PRINCIPI:\n{principles}\n\n"
        f"SENTIMENT VERSO [ENTE_TARGET] (una di 5 classi):\n{classes}\n\n"
        f"INTERLOCUZIONE: {g.INTERLOCUTION_DEFINITION['definizione']} "
        "Per gli articoli di stampa (fonte=news) usa null.\n\n"
        f"TOPIC (dal dizionario; primo = primario, max 3):\n{topic_rules}\n{topic_list}\n\n"
        "Rispondi SOLO con un array JSON, un oggetto per testo, nell'ordine dei testi:\n"
        '[{"i": 1, "sentiment": "<classe>", "rationale": "<max 20 parole>", '
        '"topics": ["<id>", ...], "interlocution": true|false|null}]'
    )


def user_prompt(items: list[tuple[str, str]]) -> str:
    """items: (fonte, testo mascherato)."""
    payload = [{"i": i, "fonte": src, "testo": text[:MAX_TEXT_CHARS]}
               for i, (src, text) in enumerate(items, 1)]
    return json.dumps(payload, ensure_ascii=False)


def build_messages(items: list[tuple[str, str]], topics: list[Topic]) -> list[dict]:
    return [{"role": "system", "content": system_prompt(topics)},
            {"role": "user", "content": user_prompt(items)}]

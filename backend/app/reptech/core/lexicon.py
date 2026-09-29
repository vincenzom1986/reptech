"""Classificatore lessicale deterministico (italiano) — ripiego senza LLM.

Usato quando l'organizzazione non ha chiavi LLM: nessun costo, nessuna rete, risultati
riproducibili. È dichiarato come tale (versione "lexicon@v1") e NON è il modello valutato in RDI.
Lavora sul testo mascherato ([ENTE_TARGET]).
"""
from __future__ import annotations

import re

from app.reptech.core.llm_labeler import PROMPT_VERSION, Label

VERSION = "lexicon@v1"

_STRONG_NEG = ("truffa", "truffato", "truffati", "truffatori", "vergogna", "vi denuncio", "denuncia", "ladri",
               "schifo", "mai più", "avvocato", "esposto", "ricorso all'abf", "rubato", "rubati", "scandalo",
               "multata", "sanzionata", "frode", "vergognoso", "inaccettabile")
_NEG = ("problema", "problemi", "non funziona", "bloccato", "bloccata", "attesa", "ritardo", "nessuna risposta",
        "non rispondono", "lento", "lenta", "disservizio", "errore", "commissioni", "pessimo", "pessima",
        "deluso", "delusa", "non riesco", "impossibile", "addebito", "reclamo", "chiuso il conto", "down",
        "che pazienza", "rimborso")
_POS = ("grazie", "ottimo", "ottima", "bene", "risolto", "gentili", "veloce", "consiglio", "soddisfatto",
        "soddisfatta", "perfetto", "bravi", "comoda", "comodo", "bella", "bello")
_STRONG_POS = ("eccezionale", "fantastico", "fantastica", "il migliore", "la migliore", "grazie di cuore",
               "straordinario", "top assoluto")
_REQUEST = ("aiuto", "come posso", "come faccio", "qualcuno sa", "rispondete", "chiedo", "vorrei sapere",
            "potete", "urgente")


def _count(text: str, terms) -> int:
    return sum(1 for t in terms if re.search(r"(?<!\w)" + re.escape(t) + r"(?!\w)", text))


def classify_text(text: str, source_type: str) -> tuple[str, bool | None]:
    t = (text or "").lower()
    sn, n, p, sp = (_count(t, x) for x in (_STRONG_NEG, _NEG, _POS, _STRONG_POS))
    score = -2 * sn - n + p + 2 * sp
    if sn and score < 0:
        cls = "fortemente negativo"
    elif score < 0:
        cls = "negativo"
    elif sp and score > 0:
        cls = "fortemente positivo"
    elif score > 0:
        cls = "positivo"
    else:
        cls = "neutro"
    inter = None
    if source_type == "post":
        inter = bool((sn or n) and score < 0) or _count(t, _REQUEST) > 0
    return cls, inter


class LexiconReptechClassifier:
    """Stessa interfaccia del backend LLM (`ReptechClassifier`)."""
    version = VERSION
    backend = "lexicon"
    batch_size = 200
    model = "lexicon"

    def classify(self, items, topics, *, db=None, org_id=None):
        out = []
        for it in items:
            cls, inter = classify_text(it.text_masked, it.source_type)
            out.append(Label(it.uid, VERSION, PROMPT_VERSION, cls, "classificazione lessicale (senza LLM)",
                             (), inter))
        return out

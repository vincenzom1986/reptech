"""Tokenizzazione minimale per le metriche di coherence e per le baseline topic (IT)."""
from __future__ import annotations

import re

_TAG_RE = re.compile(r"@?\[ENTE(?:_TARGET|_ALTRO)?\]")
_URL_RE = re.compile(r"https?://\S+|www\.\S+")
_TOKEN_RE = re.compile(r"[a-zà-öø-ÿ]+(?:'[a-zà-öø-ÿ]+)?", re.IGNORECASE)

STOPWORDS_IT = frozenset("""
a ad al allo ai agli all alla alle anche ancora avere aveva avevo abbiamo avete hanno ha ho hai
che chi ci cioè col come con contro cosa cui da dal dallo dai dagli dall dalla dalle dei degli
del dell della delle dello di dove due e è ecco era erano essere fa fare fino fra gli già
ha i il in io la le lei li lo loro lui ma me mi mia mie miei mio molto ne nei negli nel nell
nella nelle nello no noi non nostra nostro o ogni oppure per perché più poi può quale quando
quanto quella quelle quelli quello questa queste questi questo qui se sei senza si sia siamo
siete solo sono sta stato su sua sue sui sul sull sulla sulle sullo suo suoi ti tra tu tua tuo
tutti tutto un una uno vi voi già oggi ieri così sempre mai tanto poco fatto stata stati essere
dopo prima ancora ora cè c l d s un' dell' all' nell' sull' dall' po via tipo ok grazie ciao
""".split())


def tokenize(text: str, *, min_len: int = 3, stopwords: frozenset = STOPWORDS_IT) -> list[str]:
    t = _URL_RE.sub(" ", _TAG_RE.sub(" ", text or "")).lower()
    out = []
    for tok in _TOKEN_RE.findall(t):
        tok = tok.split("'")[-1]           # l'app → app
        if len(tok) >= min_len and tok not in stopwords:
            out.append(tok)
    return out

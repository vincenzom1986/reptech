"""Sentiment a regole (italiano + inglese), senza AI e senza rete.

Un dizionario di parole con un peso (-3..+3), le negazioni ("non è buono" ribalta il segno),
gli intensificatori ("molto buono" pesa di più) e qualche emoji. Il punteggio finale è in
[-1, 1] con la stessa soglia del resto del tool (>0.33 positivo, <-0.33 negativo).

Limiti dichiarati: non capisce ironia, contesto né frasi lunghe; un testo senza nessuna parola
riconosciuta vale 0.0 (neutro). È un voto di base gratuito, non sostituisce l'AI.
"""
from __future__ import annotations

import math
import re

VERSION = "rules@v1"

_TOKEN = re.compile(r"[#@]?\w+(?:['’]\w+)?", re.UNICODE)

_WORDS: dict[str, float] = {}


def _add(weight: float, words: str) -> None:
    for w in words.split():
        _WORDS[w] = weight


_add(3, "eccezionale fantastico fantastica fantastici fantastiche meraviglioso meravigliosa perfetto perfetta "
        "straordinario straordinaria incredibile adoro amo impeccabile eccellente "
        "amazing awesome fantastic perfect excellent wonderful love loved brilliant")
_add(2, "ottimo ottima ottimi ottime bravo brava bravi bellissimo bellissima bellissimi splendido splendida "
        "grande grandi super top consiglio consigliato consigliatissimo felice contento contenta soddisfatto "
        "soddisfatta soddisfazione complimenti ringrazio ringraziamo piacere gioia "
        "great good best happy nice recommend recommended thanks")
_add(1, "bene buono buona buoni buone bello bella belli belle grazie gentile gentili cortese utile veloce "
        "rapido rapida comodo comoda facile semplice chiaro chiara risolto risolta funziona funzionano "
        "migliorato migliora miglior migliore migliori piace piaciuto sicuro affidabile vincere vittoria "
        "ok like fine easy fast works helpful win")
_add(-1, "male brutto brutta brutti brutte lento lenta lenti problema problemi errore errori difficile "
         "complicato complicata confuso confusa noioso noiosa caro cara costoso costosa ritardo ritardi "
         "attesa deluso delusa delusione dubbio dubbi preoccupato preoccupata peggio peggiore peggiori "
         "bug rotto rotta guasto guasta fastidio fastidioso "
         "bad slow problem problems error issue issues broken poor worse worst expensive late")
_add(-2, "pessimo pessima pessimi pessime terribile orribile scadente inutile inaccettabile vergogna "
         "vergognoso vergognosa schifoso schifosa odio odioso arrabbiato arrabbiata furioso furiosa "
         "truffa truffato truffati disastro disastroso disservizio inadeguato fallimento fallito "
         "boicotta boicottare denuncia denunciare reclamo "
         "terrible awful horrible useless hate hated disaster scam fraud shame disgusting")
_add(-3, "schifo ladri ladro criminali criminale fregatura fregati rubato rubati nauseante "
         "disgustoso disgustosa merda fanculo "
         "garbage trash")

_EMOJI = {"😍": 3, "🥰": 3, "😊": 2, "😀": 2, "😃": 2, "😄": 2, "👍": 2, "👏": 2, "🙏": 1, "❤": 2, "❤️": 2,
          "🔥": 1, "💪": 1, "🎉": 2, "✅": 1, "😂": 1,
          "😡": -3, "🤬": -3, "😠": -3, "👎": -2, "😢": -2, "😭": -2, "💩": -3, "😞": -2, "😤": -2,
          "😒": -1, "🙄": -1, "❌": -1, "⚠": -1, "⚠️": -1}

_NEGATIONS = frozenset("non mai né nessuno nessuna niente senza no not never nothing without cannot "
                       "don't doesn't didn't isn't aren't wasn't can't won't".split())
_BOOST = frozenset("molto troppo davvero veramente assolutamente estremamente super "
                   "very really extremely totally absolutely so".split())
_DAMP = frozenset("abbastanza piuttosto quasi somewhat fairly".split())
_NEG_WINDOW = 3          # una negazione ribalta le parole entro 3 token dopo di lei
_NORMALIZER = 6.0        # s / sqrt(s^2 + K): 1 parola forte (3) ≈ 0.77, due ≈ 0.91


def score_text(text: str | None) -> float:
    """Punteggio in [-1, 1]; 0.0 se non c'è nessuna parola riconosciuta."""
    if not text:
        return 0.0
    low = text.lower().replace("’", "'")
    total = 0.0
    for ch, w in _EMOJI.items():
        if ch in low:
            total += w * min(low.count(ch), 3)
    tokens = [t.lstrip("#@") for t in _TOKEN.findall(low)]
    for i, tok in enumerate(tokens):
        w = _WORDS.get(tok)
        if w is None:
            continue
        window = tokens[max(0, i - _NEG_WINDOW):i]
        if any(t in _NEGATIONS for t in window):
            w = -w
        if i > 0 and tokens[i - 1] in _BOOST:
            w *= 1.4
        elif i > 0 and tokens[i - 1] in _DAMP:
            w *= 0.7
        total += w
    if total == 0.0:
        return 0.0
    return round(total / math.sqrt(total * total + _NORMALIZER), 3)

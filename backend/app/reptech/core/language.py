"""Lingua dedotta dal testo quando la fonte non la indica (RF-SOCIAL-OBB-011) — regola pura.

Regola interna, senza pacchetti né chiamate di rete: si contano nel testo le parole più frequenti
(articoli, preposizioni, congiunzioni, pronomi, ausiliari) di italiano, inglese, francese, tedesco e
spagnolo. Vince la lingua con più parole riconosciute. Il risultato è il codice a due lettere
minuscole, lo stesso formato dei valori forniti dalle fonti (`it`, `en`, `fr`, `de`, `es`).

Il testo non dà prove sufficienti, e la funzione restituisce `None`, quando:
- ha meno di `MIN_WORDS` parole (nomi di account, hashtag, indirizzi e numeri non sono parole);
- la lingua migliore ha meno di `MIN_HITS` parole riconosciute;
- due lingue sono a pari merito (una parola comune a più lingue, come «la» o «un», vale per tutte).
Chi salva il risultato scrive in quel caso `UNDETERMINED`, così ogni contenuto ha un valore.
"""
from __future__ import annotations

import re

UNDETERMINED = "und"            # lingua non determinata
SOURCE, DEDUCED = "fonte", "dedotta"      # origine del valore di `Mention.language`
MIN_WORDS, MIN_HITS = 3, 2

_WORDS: dict[str, frozenset[str]] = {k: frozenset(v.split()) for k, v in {
    "it": """il lo la i gli le un uno una di a da in con su per tra fra e ed o ma se che chi non è sono ho ha
             hanno abbiamo del della dello dei degli delle al alla allo ai agli alle dal dalla nel nella nei
             nelle sul sulla come più piu anche questo questa quello quella mi ti ci vi si mio mia perché
             perche quando dove cosa già gia ancora molto solo sempre mai tutto tutti grazie essere fare
             stato stata io tu lui lei noi voi loro era ne""",
    "en": """the a an of to in on at for with from by and or but if that this these those is are was were be
             been have has had do does did not no you he she it we they i my your his her our their what
             which who when where why how will would can could should there here as so than then just about
             very all any""",
    "fr": """le la les un une des du de à a au aux en dans sur pour avec par et ou mais si que qui ne pas est
             sont ai avons avez ont je tu il elle nous vous ils elles ce cette ces mon ma mes votre vos notre
             nos leur plus très tres être etre fait faire quand où comment pourquoi aussi tout tous merci
             bonjour depuis""",
    "de": """der die das den dem des ein eine einen einem einer und oder aber wenn dass ist sind war waren
             bin habe hat haben ich du er sie es wir ihr nicht kein keine mit von zu zum zur auf für aus bei
             nach über um im am als auch noch nur schon sehr wie was wo wann warum mein meine unser man kann
             wird werden wurde danke bitte immer seit dieser diese dieses""",
    "es": """el la los las un una unos unas de del a al en con por para sin sobre y e o u pero si que quien
             no es son está esta están estan he ha han hemos soy yo tú tu él ella nosotros ellos mi mis su
             sus lo le les me te se nos más mas muy también tambien como cuando donde qué porque todo todos
             gracias hola este esto ese esa ser estar hay ya desde hace""",
}.items()}

_NOISE_RE = re.compile(r"https?://\S+|www\.\S+|\S+@\S+|[@#]\w+")       # indirizzi, e-mail, account, hashtag
_WORD_RE = re.compile(r"[^\W\d_]+")                                    # sole lettere (accentate comprese)


def detect(text: str | None) -> str | None:
    """Codice a due lettere della lingua del testo, oppure None se le prove non bastano."""
    words = _WORD_RE.findall(_NOISE_RE.sub(" ", (text or "").lower()))
    if len(words) < MIN_WORDS:
        return None
    scores = sorted(((sum(w in vocab for w in words), lang) for lang, vocab in _WORDS.items()), reverse=True)
    (best, lang), (second, _) = scores[0], scores[1]
    if best < MIN_HITS or best == second:
        return None
    return lang


# codici a tre lettere (ISO 639-2/3, anche nella variante bibliografica) delle cinque lingue riconosciute
_THREE_LETTERS = {"ita": "it", "eng": "en", "fra": "fr", "fre": "fr", "deu": "de", "ger": "de", "spa": "es"}
_TWO_LETTERS_RE = re.compile(r"[a-z]{2}")


def normalize_source(value: str | None) -> str | None:
    """Lingua indicata dalla fonte nella forma usata nei dati, oppure None se la fonte non la indica.

    - vuota, fatta di spazi o `und` (anche `und-…`): non indicata → None (si deduce dal testo);
    - codice con regione o variante (`it-IT`, `it_IT`): conta la lingua, prima di `-` o `_`;
    - codice a due lettere (`IT`, ` it `): in minuscolo; codice a tre lettere di una delle cinque
      lingue riconosciute (`ita`, `eng`, `fra`/`fre`, `deu`/`ger`, `spa`): il corrispondente a due;
    - qualunque altro valore resta com'è, senza spazi ai bordi e in minuscolo."""
    v = (value or "").strip().lower()
    if not v:
        return None
    primary = re.split(r"[-_]", v, maxsplit=1)[0].strip()
    if primary == UNDETERMINED:
        return None
    if _TWO_LETTERS_RE.fullmatch(primary):
        return primary
    return _THREE_LETTERS.get(primary, v)

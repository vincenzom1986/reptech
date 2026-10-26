"""Scoperta di temi e brand SENZA AI: statistica sui testi, deterministica, nessun accesso al DB.

Sono PROPOSTE per gli editor (temi manuali, brand tracciati): nulla viene salvato da qui.

Temi (porting dello spike ``spike_cluster.py``):
  1. parole >= 4 lettere (URL, @menzioni e ``#`` tolti), minuscole, senza stopword IT/EN,
     parole di servizio, «conversazione generica», mesi/giorni e termini dei brand tracciati;
  2. candidati = parole in >= ``min_df`` documenti (soglia scalata sul campione) e <= 20% dei
     documenti; si tengono le 260 con punteggio df·log(N/df);
  3. similarità di co-occorrenza ``c / sqrt(df_a·df_b)`` (c >= c_min, s >= 0,10);
  4. comunità per propagazione di etichette (25 giri, ordine fisso, pareggi deterministici);
  5. gruppo valido se ha >= 3 termini; copertura = documenti con >= 2 delle parole PROPOSTE;
  6. un tema che copre > 35% del campione viene ri-diviso sul solo suo sottoinsieme (profondità 1),
     senza le parole già proposte per i temi.
Calcolo su un indice invertito (testi per parola) e maschere di bit: nessun insieme di parole
tenuto per ogni testo (memoria contenuta anche su 10.000 testi lunghi).
Hashtag e @menzioni ricorrenti diventano parole chiave in più del tema che li contiene.

Brand: sequenze di 1-3 parole con iniziale maiuscola NON a inizio frase, varianti di maiuscole
unite (``Veralab``/``VeraLab``), escluse città/paesi/mesi/piattaforme/parole comuni, richieste
>= 10 mention e >= 3 canali (meno se il progetto ha pochi canali); le mention sono contate con
lo stesso motore del filtro brand (risultato identico a ``brand_store.match_counts``, ma più veloce)
e le proposte a 0 scartate. Le mention sono quelle DEL CAMPIONE (vedi ``sample``).
"""
from __future__ import annotations

import math
import re
import sys
from array import array
from collections import Counter, defaultdict, deque
from itertools import repeat
from typing import Iterable

from app.metrics.insights import STOPWORDS

# --- parametri (spec 2026-10-26-discovery-no-ai) -------------------------------------------
MAX_TERMS = 260
MAX_DF_SHARE = 0.20
MIN_SIM = 0.10
LP_ROUNDS = 25
MIN_GROUP_TERMS = 3
SPLIT_SHARE = 0.35
MAX_THEMES = 20          # come l'editor manuale
MAX_SUBTHEMES = 6
KEYWORDS_PER_THEME = 10  # parole proposte (il gruppo può averne di più)
TAGS_PER_THEME = 3
TAG_MAX_DF_SHARE = 0.50       # un tag presente in mezzo corpus non caratterizza nulla
TAG_MIN_CONCENTRATION = 0.60  # quota dei testi col tag che deve cadere nel tema
MIN_DOCS = 20            # sotto, nessuna statistica affidabile

BRAND_MIN_MENTIONS = 10
BRAND_MIN_CHANNELS = 3
MAX_BRANDS = 30
BRAND_NAME_MAX = 40

_URL_RE = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
_HANDLE_RE = re.compile(r"(?<!\w)@\w+", re.UNICODE)
# parola intera di sole lettere: «abc123» o «nome_utente» non producono «abc»/«nome»
# (assign_themes, che usa (?<!\w)kw(?!\w), non li troverebbe)
_TERM_RE = re.compile(r"(?<!\w)[^\W\d_]{4,}(?!\w)", re.UNICODE)
_TAG_RE = re.compile(r"(?<![\w#@])([#@])([^\W_][\w]{2,})", re.UNICODE)

# parole di servizio (oltre a insights.STOPWORDS), IT + EN
_SERVICE = {
    "anche", "sono", "come", "della", "delle", "degli", "dello", "dalla", "dalle", "dagli",
    "nella", "nelle", "negli", "sulla", "sulle", "sugli", "alla", "alle", "agli", "questo",
    "questa", "questi", "queste", "quello", "quella", "quelli", "quelle", "tutti", "tutto",
    "tutte", "tutta", "ogni", "dopo", "prima", "molto", "molti", "molte", "molta", "solo",
    "ancora", "perché", "perche", "quando", "essere", "hanno", "stato", "stati", "stata",
    "state", "fatto", "fare", "fatta", "più", "può", "però", "cosa", "cose", "anni", "anno",
    "nuovo", "nuova", "nuovi", "nuove", "loro", "nostro", "nostra", "nostri", "nostre",
    "vostro", "vostra", "suoi", "sue", "suo", "sua", "mio", "mia", "miei", "mie", "tuo",
    "tua", "tuoi", "tue", "dove", "mentre", "senza", "contro", "verso", "fino", "circa",
    "sempre", "mai", "già", "qui", "quindi", "allora", "invece", "oppure", "ovvero", "cioè",
    "altro", "altra", "altri", "altre", "stesso", "stessa", "stessi", "tanto", "tanta",
    "tanti", "tante", "poco", "poca", "pochi", "poche", "troppo", "troppi", "quale", "quali",
    "quanto", "quanta", "quanti", "quante", "qualche", "nessuno", "nessuna", "niente",
    "nulla", "sarà", "sarebbe", "sono", "siamo", "avere", "aveva", "avevo", "abbia", "essere",
    "erano", "fosse", "viene", "vengono", "stare", "stanno", "stava", "deve", "devono",
    "dovrebbe", "posso", "puoi", "possono", "potrebbe", "vuoi", "voglio", "vuole", "vogliono",
    "dire", "detto", "dice", "dicono", "fanno", "faccio", "fare", "volta", "volte", "modo",
    "parte", "tipo", "ecco", "dall", "dell", "nell", "sull", "all", "quest", "quell",
    "with", "that", "this", "from", "have", "your", "will", "what", "about", "more", "they",
    "their", "been", "were", "would", "could", "there", "here", "when", "where", "which",
    "while", "into", "than", "then", "them", "these", "those", "also", "only", "just", "some",
    "such", "like", "very", "much", "many", "most", "other", "over", "after", "before",
    "because", "being", "does", "doing", "done", "each", "even", "ever", "every", "should",
    "still", "through", "under", "until", "upon", "whom", "whose", "within", "without",
    "it's", "dont", "don't", "cant", "can't", "isn't", "im",
}

# «conversazione generica»: parole frequenti nei social che non fanno un tema da sole
GENERIC = {
    "ciao", "grazie", "salve", "buongiorno", "buonasera", "buonanotte", "scritto", "scrivi",
    "scrivere", "scrivo", "link", "meglio", "peggio", "caso", "bene", "male", "bello", "bella",
    "belli", "belle", "bellissimo", "bellissima", "brava", "bravo", "bravi", "brave",
    "davvero", "proprio", "comunque", "qualcosa", "qualcuno", "nessuno", "sempre", "giorno",
    "giorni", "oggi", "ieri", "domani", "stasera", "adesso", "subito", "presto", "tardi",
    "volta", "volte", "grande", "grandi", "piccolo", "piccola", "vero", "vera", "veramente",
    "tantissimo", "tantissimi", "tantissime", "sicuro", "sicuramente", "ragazzi", "ragazze",
    "ragazza", "ragazzo", "amica", "amico", "amiche", "amici", "persone", "persona", "gente",
    "tempo", "momento", "posto", "cosa", "cose", "fatto", "visto", "vedere", "guarda",
    "guardare", "sentire", "sento", "penso", "credo", "pensare", "capito", "sapere", "sapete",
    "so", "anzi", "infatti", "magari", "forse", "almeno", "abbastanza", "ormai", "insieme",
    "tutto", "niente", "basta", "certo", "certamente", "okay", "ahah", "ahahah", "ahaha",
    "haha", "hahaha", "lol", "wow", "omg", "sisi", "nono", "buono", "buona", "buoni", "buone",
    "nuovo", "primo", "prima", "ultimo", "ultima", "ultimi", "altro", "post", "video", "foto",
    "commento", "commenti", "pagina", "profilo", "seguire", "segui", "seguimi", "condividi",
    "clicca", "scopri", "leggi", "vedi", "trovi", "grazie", "amore", "cuore", "voglio",
    "vorrei", "avrei", "spero", "speriamo", "dici", "sembra", "mettere", "messo", "preso",
    "prendere", "dato", "dare", "andare", "andato", "vado", "arriva", "arrivato", "uscito",
    "nome", "numero", "tipo", "parte", "fine", "inizio", "mondo", "vita", "casa",
    # frasi di servizio delle risposte (customer care, call to action)
    "darti", "aiutarti", "aiutare", "contattarci", "contattaci", "controlla", "controllare",
    "inviato", "inviare", "inviaci", "scriverci", "scrivici", "risponderti", "rispondere",
    "assolutamente", "provare", "provato", "provata", "devo", "devi", "appena", "possibile",
    "unico", "unica", "consigliamo", "suggeriamo", "direttamente", "aspettiamo", "aspetto",
    "presente", "durante", "intero", "intera", "vediamo", "continua", "fuori", "usare",
    "utilizzare", "utilizzo", "trovare", "trovato", "bisogno", "piace", "piacciono", "piaciuto",
    "stessa", "molto", "tantissimo", "volevo", "vorremmo", "potete", "potrai", "puoi",
    "para", "como", "pero", "muy", "esta",
    "really", "thanks", "thank", "love", "good", "great", "best", "nice", "today", "time",
    "people", "know", "think", "want", "need", "make", "made", "look", "looks", "going",
    "come", "back", "well", "right", "thing", "things", "something", "someone", "yeah",
    "please", "check", "click", "link", "follow", "share", "post", "video", "photo", "new",
    "first", "last", "year", "years", "week", "day", "days",
}

MONTHS_DAYS = {
    "gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto",
    "settembre", "ottobre", "novembre", "dicembre", "lunedì", "lunedi", "martedì", "martedi",
    "mercoledì", "mercoledi", "giovedì", "giovedi", "venerdì", "venerdi", "sabato", "domenica",
    "january", "february", "march", "april", "june", "july", "august", "september",
    "october", "november", "december", "monday", "tuesday", "wednesday", "thursday", "friday",
    "saturday", "sunday", "weekend",
}

# hashtag di pura viralità: non caratterizzano un tema
_GENERIC_TAGS = {
    "foryou", "foryoupage", "fyp", "fy", "perte", "neiperte", "viral", "viralvideo",
    "viralvideos", "virale", "trending", "trend", "explore", "explorepage", "reels", "reel",
    "instagood", "instagram", "tiktok", "love", "follow", "like", "likes", "photooftheday",
    "picoftheday", "italia", "italy", "news", "video", "foto", "ootd", "instadaily",
}

# brand: città, paesi, piattaforme e parole spesso scritte con la maiuscola
_PLACES = {
    "italia", "italy", "europa", "europe", "francia", "germania", "spagna", "inghilterra",
    "regno", "unito", "stati", "uniti", "usa", "america", "cina", "giappone", "russia",
    "ucraina", "svizzera", "austria", "grecia", "portogallo", "olanda", "belgio", "brasile",
    "londra", "parigi", "berlino", "madrid", "new york", "roma", "milano", "napoli", "torino",
    "palermo", "genova", "bologna", "firenze", "bari", "catania", "venezia", "verona",
    "messina", "padova", "trieste", "brescia", "parma", "modena", "reggio", "perugia",
    "cagliari", "pescara", "salerno", "lecce", "rimini", "bergamo", "monza", "como",
    "lombardia", "lazio", "campania", "sicilia", "sardegna", "piemonte", "veneto", "toscana",
    "puglia", "calabria", "liguria", "emilia", "romagna", "marche", "abruzzo", "umbria",
    "trentino", "friuli", "basilicata", "molise", "valle", "aosta", "sud", "nord", "centro",
}
_PLATFORMS = {
    "instagram", "facebook", "tiktok", "youtube", "twitter", "whatsapp", "telegram",
    "linkedin", "threads", "pinterest", "reddit", "snapchat", "twitch", "online", "news",
    "web", "blog", "forum", "online news", "rss", "rss feed",
}
_COMMON_CAPS = {
    "natale", "pasqua", "capodanno", "ferragosto", "halloween", "black friday",
    "cyber monday", "san valentino", "festa", "dio", "gesù", "madonna", "papa", "signore",
    "dott", "dottor", "dottore", "prof", "sig", "sig.ra", "sindaco", "presidente",
    "ministro", "governo", "comune", "regione", "provincia", "stato", "repubblica",
    "the", "and", "for", "you", "our", "your", "this", "that", "with", "from", "new", "best",
    "top", "one", "all", "get", "how", "why", "what", "who", "not", "but", "free", "here",
    "now", "see", "via", "per", "con", "non", "che", "chi", "the best", "made", "make", "love",
    "link", "bio", "dm", "info", "shop", "sale", "promo", "codice", "sconto", "ciao",
    "grazie", "buongiorno", "buonasera", "ecco", "allora", "comunque", "oggi", "domani",
    "ieri", "anche", "quando", "come", "dove", "perché", "questo", "questa", "tutti",
    "sono", "ogni", "molto", "ancora", "solo", "sempre", "prima", "dopo", "nuovo", "nuova",
    "amazon prime", "breaking", "ultima ora", "video", "foto", "post", "reel", "live",
    "ceo", "ltd", "spa", "srl", "inc", "official", "ufficiale",
}

_BAD_THEME_TERMS = STOPWORDS | _SERVICE | GENERIC | MONTHS_DAYS


# --- temi ---------------------------------------------------------------------------------

def _clean_text(text: str, url_free: bool = False) -> str:
    t = text or ""
    if not url_free:
        t = _URL_RE.sub(" ", t)
    return _HANDLE_RE.sub(" ", t).replace("#", " ").lower()


def _brand_words(brand_terms: Iterable[str]) -> set[str]:
    out: set[str] = set()
    for b in brand_terms or ():
        b = str(b or "").strip().lower()
        if not b:
            continue
        out.add(b)
        out.update(w for w in re.split(r"[^\w]+", b) if len(w) >= 4)
    return out


def _doc_terms(text: str, banned: set[str], url_free: bool = False) -> set[str]:
    return {w for w in _TERM_RE.findall(_clean_text(text, url_free)) if w not in banned}


def _doc_tags(text: str, url_free: bool = False) -> set[str]:
    """Hashtag e @menzioni del testo grezzo (minuscolo, con il prefisso)."""
    out: set[str] = set()
    for pref, body in _TAG_RE.findall(text if url_free else _URL_RE.sub(" ", text or "")):
        b = body.lower()
        if b in _GENERIC_TAGS or b.isdigit():
            continue
        out.add(pref + b)
    return out


# --- indice invertito a maschere di bit -----------------------------------------------------
# Ogni termine ha la lista (array di interi) dei testi che lo contengono; per i soli candidati si
# costruisce una maschera: un intero dove il testo i è il byte i (valore 0/1). AND + bit_count
# danno co-occorrenze e coperture senza tenere in memoria un insieme di parole per ogni testo.

def _index(texts: list[str], banned: set[str], tag_banned: set[str]) -> tuple[dict, dict]:
    postings: dict[str, array] = {}
    tag_postings: dict[str, array] = {}
    for i, text in enumerate(texts):
        text = _URL_RE.sub(" ", text)
        for w in _doc_terms(text, banned, url_free=True):
            a = postings.get(w)
            if a is None:
                a = postings[sys.intern(w)] = array("I")
            a.append(i)
        for g in _doc_tags(text, url_free=True):
            if g[1:] in tag_banned:
                continue
            a = tag_postings.get(g)
            if a is None:
                a = tag_postings[sys.intern(g)] = array("I")
            a.append(i)
    return postings, tag_postings


def _mask(ids, n: int) -> int:
    ba = bytearray(n)
    deque(map(ba.__setitem__, ids, repeat(1)), maxlen=0)
    return int.from_bytes(ba, "little")


def _mask_ids(mask: int, n: int) -> list[int]:
    raw = mask.to_bytes(n, "little")
    return [i for i, b in enumerate(raw) if b]


def _scaled_min_df(n: int) -> int:
    # 15 documenti su ~5.000 (spike), proporzionale al campione, mai sotto 3
    return max(3, round(n * 15 / 5000))


def _cluster(postings: dict[str, array], n: int, universe: int | None = None,
             excluded: set[str] = frozenset()) -> list[dict]:
    """Gruppi di termini per co-occorrenza sui testi di ``universe`` (maschera; None = tutti).

    Ritorna ``[{terms (ordinati per centralità), cover (maschera), count, all_cover}]``."""
    if universe is None:
        m = n
        df = {t: len(a) for t, a in postings.items() if t not in excluded}
    else:
        m = universe.bit_count()
        ub = universe.to_bytes(n, "little")
        floor = _scaled_min_df(m)
        df = {t: sum(map(ub.__getitem__, a)) for t, a in postings.items()
              if len(a) >= floor and t not in excluded}
    if m < MIN_DOCS:
        return []
    min_df = _scaled_min_df(m)
    c_min = max(2, round(min_df * 0.4))
    cand = [(t, c) for t, c in df.items() if min_df <= c <= MAX_DF_SHARE * m]
    if not cand:
        return []
    weight = {t: c * math.log(m / c) for t, c in cand}
    cand.sort(key=lambda x: (-weight[x[0]], x[0]))
    terms = sorted(t for t, _ in cand[:MAX_TERMS])
    masks = {}
    for t in terms:
        mk = _mask(postings[t], n)
        masks[t] = mk if universe is None else mk & universe

    adj: dict[str, dict[str, float]] = {t: {} for t in terms}
    for i, a in enumerate(terms):
        ma, da = masks[a], df[a]
        for b in terms[i + 1:]:
            c = (ma & masks[b]).bit_count()
            if c < c_min:
                continue
            s = c / math.sqrt(da * df[b])
            if s >= MIN_SIM:
                adj[a][b] = s
                adj[b][a] = s

    label = {t: t for t in terms}
    order = sorted(terms, key=lambda t: (-df[t], t))
    for _ in range(LP_ROUNDS):
        changed = False
        for t in order:
            if not adj[t]:
                continue
            score: dict[str, float] = defaultdict(float)
            for nb in sorted(adj[t]):
                score[label[nb]] += adj[t][nb]
            best = max(score.items(), key=lambda kv: (round(kv[1], 9), -len(kv[0]), kv[0]))[0]
            if best != label[t]:
                label[t] = best
                changed = True
        if not changed:
            break

    groups: dict[str, list[str]] = defaultdict(list)
    for t in terms:
        groups[label[t]].append(t)
    out: list[dict] = []
    for ts in groups.values():
        if len(ts) < MIN_GROUP_TERMS:
            continue
        gset = set(ts)
        # centralità = somma delle similarità verso gli altri membri: la parola più caratteristica
        central = {t: sum(w for nb, w in adj[t].items() if nb in gset) for t in ts}
        ts.sort(key=lambda t: (-round(central[t], 9), -df[t], t))
        # copertura = testi con >= 2 delle parole PROPOSTE (quelle che l'utente vede e salva)
        cover = _at_least_two([masks[t] for t in ts[:KEYWORDS_PER_THEME]])
        count = cover.bit_count()
        if not count:
            continue
        out.append({"terms": ts, "cover": cover, "count": count,
                    "all_cover": _at_least_two([masks[t] for t in ts])})
    out.sort(key=lambda g: (-g["count"], g["terms"][0]))
    return out


def _at_least_two(masks: list[int]) -> int:
    once = twice = 0
    for mk in masks:
        twice |= once & mk
        once |= mk
    return twice


def _theme_tags(cover: int, tag_masks: dict[str, int], tag_df: dict[str, int],
                claimed: set[str], words: set[str]) -> list[str]:
    """Hashtag/@account ricorrenti (già filtrati per frequenza) che stanno soprattutto nel tema.
    Un ``#x`` la cui parola ``x`` è già proposta non si ripete: la parola trova anche l'hashtag."""
    in_cover = {t: (mk & cover).bit_count() for t, mk in tag_masks.items()
                if t not in claimed and t[1:] not in words}
    picked = []
    for tag, c in sorted(in_cover.items(), key=lambda kv: (-kv[1], kv[0])):
        if c >= max(2, TAG_MIN_CONCENTRATION * tag_df[tag]):   # sta soprattutto in questo tema
            picked.append(tag)
        if len(picked) >= TAGS_PER_THEME:
            break
    return picked


def _name(term: str) -> str:
    return term[:1].upper() + term[1:]


def discover_themes(docs: list[str], *, brand_terms: Iterable[str] = ()) -> dict:
    """Temi proposti dai testi ``docs``. Deterministico: stesso input -> stesso output.

    Ritorna ``{themes:[{name, keywords[], coverage, subthemes:[{name, keywords[], coverage}]}],
    coverage_total, sample}``; ``coverage`` = testi con >= 2 delle parole proposte (hashtag esclusi)."""
    texts = [t for t in (docs or []) if isinstance(t, str) and t.strip()]
    n = len(texts)
    brand_low = _brand_words(brand_terms)
    # i brand valgono anche come hashtag/account scritti senza spazi (#corriereexpress)
    tag_banned = brand_low | {b.replace(" ", "") for b in brand_low}
    postings, tag_postings = _index(texts, _BAD_THEME_TERMS | brand_low, tag_banned)
    min_df = _scaled_min_df(n)
    tag_df = {g: len(a) for g, a in tag_postings.items()
              if min_df <= len(a) <= TAG_MAX_DF_SHARE * n}
    tag_masks = {g: _mask(tag_postings[g], n) for g in sorted(tag_df)}
    del tag_postings

    groups = _cluster(postings, n)[:MAX_THEMES]
    # le parole proposte per tutti i temi: un sottotema si riconosce da ciò che resta
    shown = {t for g in groups for t in g["terms"][:KEYWORDS_PER_THEME]}
    covered = 0
    claimed_tags: set[str] = set()
    themes: list[dict] = []
    for g in groups:
        covered |= g["cover"]
        words = g["terms"][:KEYWORDS_PER_THEME]
        tags = _theme_tags(g["all_cover"], tag_masks, tag_df, claimed_tags, set(words))
        claimed_tags.update(tags)
        subthemes: list[dict] = []
        if n and g["count"] > SPLIT_SHARE * n:
            for sg in _cluster(postings, n, g["cover"], shown)[:MAX_SUBTHEMES]:
                subthemes.append({"name": _name(sg["terms"][0]),
                                  "keywords": sg["terms"][:KEYWORDS_PER_THEME],
                                  "coverage": sg["count"]})
        themes.append({"name": _name(words[0]), "keywords": words + tags,
                       "coverage": g["count"], "subthemes": subthemes})
    # nomi unici fra temi e sottotemi (prima i temi, poi i sottotemi nell'ordine)
    _dedupe_names(themes + [s for t in themes for s in t["subthemes"]])
    return {"themes": themes, "coverage_total": covered.bit_count(), "sample": n}


def _dedupe_names(themes: list[dict]) -> None:
    seen: set[str] = set()
    for t in themes:
        base = t["name"]
        name, k = base, 2
        while name.casefold() in seen:
            name, k = f"{base} {k}", k + 1
        t["name"] = name
        seen.add(name.casefold())


# --- brand --------------------------------------------------------------------------------

_CAP_WORD = r"[A-ZÀ-ÖØ-Þ][\w&'’\-]*[A-Za-zÀ-ÿ0-9]"
_CAP_SEQ_RE = re.compile(r"(?<![\w@#&'’\-])(%s(?:[ ]%s){0,2})(?![\w&'’\-])" % (_CAP_WORD, _CAP_WORD),
                         re.UNICODE)
_TAGS_ALL_RE = re.compile(r"[#@]\w+", re.UNICODE)
# una parola singola è un nome proprio se, quando compare, è scritta con la maiuscola almeno
# metà delle volte («Crema», «Store» si scrivono soprattutto minuscole), oppure se è usata come
# @account in almeno BRAND_HANDLE_DOCS testi (``@overskin``: i social la scrivono minuscola)
BRAND_MIN_CAP_SHARE = 0.50
BRAND_HANDLE_DOCS = 3
_SENTENCE_END = set(".!?…\n\r\t|•·")
_NOT_START = set(",;:()[]-–—'\"«»“”/&+*=")


def _sentence_start(text: str, pos: int) -> bool:
    """Vero se la parola in ``pos`` apre una frase: inizio testo, dopo . ! ? … a capo, o dopo
    un'emoji/simbolo (nei social una frase nuova parte spesso dopo un'emoji)."""
    i = pos - 1
    while i >= 0 and text[i] == " ":
        i -= 1
    if i < 0:
        return True
    ch = text[i]
    if ch in _SENTENCE_END:
        return True
    if ch.isalnum() or ch in _NOT_START:
        return False
    return True   # emoji, simboli


def _bad_brand(low: str) -> bool:
    if low in STOPWORDS or low in _SERVICE or low in MONTHS_DAYS or low in _PLACES \
            or low in _PLATFORMS or low in _COMMON_CAPS or low in GENERIC:
        return True
    words = low.split(" ")
    # «Banca Roma» resta; «Milano Roma» o «Lunedì Mattina» no: ogni parola è da escludere
    if all(w in STOPWORDS or w in _SERVICE or w in MONTHS_DAYS or w in _PLACES or w in _COMMON_CAPS
           or w in GENERIC or w in _PLATFORMS for w in words):
        return True
    if words[0] in STOPWORDS or words[-1] in STOPWORDS:
        return True
    if len(low) < 3 or len(low) > BRAND_NAME_MAX or low.replace(" ", "").isdigit():
        return True
    return False


def _candidates(clean: str) -> set[str]:
    """Sequenze maiuscole di un testo GIÀ senza URL."""
    found: set[str] = set()
    for m in _CAP_SEQ_RE.finditer(clean):
        seq = m.group(1)
        start = m.start(1)
        words = seq.split(" ")
        at_start = _sentence_start(clean, start)
        # tutte le sotto-sequenze contigue: «Pixi Lip Tone» propone anche «Pixi»; a inizio frase
        # la prima parola DA SOLA non conta (è maiuscola perché apre la frase), «Estetista Cinica» sì
        for i in range(len(words)):
            for j in range(i + 1, len(words) + 1):
                if at_start and i == 0 and j == 1:
                    continue
                found.add(" ".join(words[i:j]))
    return found


def _lower_counts(clean_texts: Iterable[str], words: set[str]) -> Counter:
    """In quanti testi (già senza URL) ciascuna parola di ``words`` compare scritta tutta in
    minuscolo, fuori da hashtag e @menzioni. Una sola regex per tutte le parole cercate."""
    out: Counter = Counter()
    if not words:
        return out
    pat = re.compile(r"(?<![\w#@])(%s)(?![\w'’\-])" % "|".join(
        re.escape(w) for w in sorted(words, key=lambda w: (-len(w), w))), re.UNICODE)
    for clean in clean_texts:
        if any(w in clean for w in words):   # condizione necessaria, molto più economica
            out.update(set(pat.findall(_TAGS_ALL_RE.sub(" ", clean))))
    return out


def _display_name(variants: Counter) -> str:
    """Variante più frequente; a pari merito quella con più maiuscole interne (VeraLab), poi
    l'ordine alfabetico."""
    return max(variants.items(),
               key=lambda kv: (kv[1], sum(c.isupper() for c in kv[0][1:]) > 0, kv[0]))[0]


# --- conteggio veloce, identico a brand_store.match_counts ----------------------------------
# match_counts esegue ogni regex su ogni testo (10.000 x 60 ricerche su testi lunghi = ~15 s).
# Qui la regex è la STESSA (themes._compile_matchers) ma parte solo se la parola chiave compare
# nel testo minuscolo: per una parola chiave ASCII è una condizione necessaria, tranne per i pochi
# caratteri che re.IGNORECASE fa corrispondere a lettere ASCII pur avendo un minuscolo diverso
# (ı ſ İ, segno Kelvin…): i testi che li contengono passano sempre dalla regex.

_UNSAFE_CHARS: frozenset[str] | None = None


def _unsafe_chars() -> frozenset[str]:
    global _UNSAFE_CHARS
    if _UNSAFE_CHARS is None:
        from re import _casefix
        reach = set()
        for k, vals in _casefix._EXTRA_CASES.items():
            if k < 128:
                reach.update(chr(v) for v in vals)
        out = set()
        for cp in range(128, 0x1F000):   # oltre non ci sono lettere con maiuscola
            ch = chr(cp)
            low = ch.lower()
            if len(low) != 1 or low in reach or (low.isascii() and low != ch.casefold()) \
                    or (low.isascii() and ch.upper().lower() != low):
                out.add(ch)
        out.update("\u03a3\u03c2\u03c3")   # sigma: minuscolo dipendente dal contesto
        _UNSAFE_CHARS = frozenset(out)
    return _UNSAFE_CHARS


def _match_counts(texts: list[str], brands: list[dict]) -> dict[str, int]:
    from app.metrics.brand_store import _pseudo_taxonomy
    from app.metrics.themes import _compile_matchers

    counts = {b["name"]: 0 for b in brands}
    if not texts or not brands:
        return counts
    tax = _pseudo_taxonomy(brands)
    pats = dict(_compile_matchers(tax))
    needles = {}
    for t in tax:
        kws = [k for k in t.get("keywords", []) if k]
        # parola chiave non ASCII: niente scorciatoia, sempre la regex
        needles[t["id"]] = None if not all(k.isascii() for k in kws) else [k.lower() for k in kws]
    unsafe = _unsafe_chars()
    safe, risky = [], []
    for text in texts:
        text = text or ""
        if not text.isascii() and not unsafe.isdisjoint(text):
            risky.append(text)
        else:
            safe.append((text, text.lower()))
    hits = {}
    for tid, pat in pats.items():
        nd = needles[tid]
        if nd is None:
            hits[tid] = sum(1 for t, _ in safe if pat.search(t))
        elif len(nd) == 1:
            k = nd[0]
            # nei testi «sicuri» lower() non cambia la lunghezza: la prima occorrenza nel minuscolo
            # è la prima posizione utile anche nell'originale (la lookbehind vede prima di pos)
            hits[tid] = sum(1 for t, low in safe if (p := low.find(k)) >= 0 and pat.search(t, p))
        else:
            hits[tid] = sum(1 for t, low in safe if any(k in low for k in nd) and pat.search(t))
        hits[tid] += sum(1 for t in risky if pat.search(t))
    for b in brands:
        counts[b["name"]] = hits.get(str(b["name"]).strip().lower(), 0)
    return counts


def discover_brands(rows_text_channel: Iterable[tuple[str, str | None]], *,
                    existing: Iterable[str] = ()) -> dict:
    """Brand proposti da ``[(testo, canale)]``. Deterministico.

    Ritorna ``{brands:[{name, keywords[], mentions, channels}], sample}``: ``mentions`` = testi DEL
    CAMPIONE che il brand trova, contati come ``brand_store.match_counts`` (proposte a 0 scartate),
    ordinate per mention."""
    from app.ai.themes import _is_brand_keyword

    rows = [(t, (c or "").strip()) for t, c in (rows_text_channel or [])
            if isinstance(t, str) and t.strip()]
    n = len(rows)
    existing_terms = {str(e or "").strip().lower() for e in existing if str(e or "").strip()}
    n_channels = len({c for _, c in rows if c})
    # progetti senza canale: la regola dei canali non si può applicare
    min_ch = 0 if n_channels == 0 else (BRAND_MIN_CHANNELS if n_channels >= 4 else min(2, n_channels))

    variants: dict[str, Counter] = defaultdict(Counter)
    docs: Counter = Counter()
    chans: dict[str, set[str]] = defaultdict(set)
    handle_docs: Counter = Counter()
    cleans: list[str] = []
    for text, ch in rows:
        clean = _URL_RE.sub(" ", text)
        cleans.append(clean)
        if "@" in clean:
            handle_docs.update({h[1:].lower() for h in _HANDLE_RE.findall(clean)})
        per_doc: dict[str, str] = {}
        for cand in _candidates(clean):
            low = cand.lower()
            if _bad_brand(low):
                continue
            per_doc.setdefault(low, cand)
            variants[low][cand] += 1
        for low in per_doc:
            docs[low] += 1
            if ch:
                chans[low].add(ch)

    base = [low for low, c in docs.items()
            if c >= BRAND_MIN_MENTIONS and len(chans[low]) >= min_ch
            and not (existing_terms and _is_brand_keyword(low, existing_terms))]
    need = {low for low in base if " " not in low and handle_docs[low] < BRAND_HANDLE_DOCS}
    lower_docs = _lower_counts(cleans, need)
    del cleans
    picked = [low for low in base
              if low not in need or docs[low] >= BRAND_MIN_CAP_SHARE * (docs[low] + lower_docs[low])]
    # una sequenza più lunga che compare (quasi) solo insieme a una più corta già proposta
    # è un caso particolare della più corta («Oggi Veralab» con «Veralab»): si tiene la più corta;
    # se invece la sequenza copre almeno metà delle mention della parte («Cristina Fogazzi» con
    # «Cristina») la parte cede il posto all'intero
    picked_set = set(picked)
    drop: set[str] = set()
    for low in picked:
        words = low.split(" ")
        if len(words) == 1:
            continue
        for i in range(len(words)):
            for j in range(i + 1, len(words) + 1):
                sub = " ".join(words[i:j])
                if sub == low or sub not in picked_set:
                    continue
                if docs[low] >= 0.5 * docs[sub]:
                    drop.add(sub)      # la parte vive soprattutto dentro l'intero
                else:
                    drop.add(low)      # l'intero è un caso particolare della parte
    picked = [p for p in picked if p not in drop]
    picked.sort(key=lambda low: (-docs[low], low))
    picked = picked[:MAX_BRANDS * 2]

    cands = [{"name": _display_name(variants[low]), "keywords": [_display_name(variants[low])]}
             for low in picked]
    counts = _match_counts([t for t, _ in rows], cands)
    out = []
    for c, low in zip(cands, picked):
        m = counts.get(c["name"], 0)
        if m <= 0:
            continue
        out.append({**c, "mentions": m, "channels": len(chans[low])})
    out.sort(key=lambda b: (-b["mentions"], b["name"].lower()))
    return {"brands": out[:MAX_BRANDS], "sample": n}


# --- campione dal DB (l'unica parte non pura) ---------------------------------------------

SAMPLE_CAP = 10_000
SAMPLE_TEXT_CHARS = 3_000   # 10.000 x 3.000 car. = al più ~30 MB di testo per richiesta
_SAMPLE_BLOCK = 1_000


def discovery_sample(db, project_id: int, *, exclude_spam: bool = True,
                     exclude_duplicates: bool = True, cap: int = SAMPLE_CAP) -> tuple[list[dict], bool]:
    """``([{text, channel}], exact)``: campione a passo REGOLARE delle mention con testo.

    Come ``theme_manual.text_sample``: si leggono prima i soli id (ordinati), se sono più di
    ``cap`` se ne sceglie uno ogni n/cap con aritmetica intera (stessa scelta a ogni chiamata),
    poi i testi troncati in SQL solo per gli id scelti. ``exact`` = intero progetto, nessun troncamento."""
    from sqlalchemy import func, select

    from app.metrics.sql_summary import _summary_where
    from app.models import Mention

    conds = _summary_where(project_id, None, None, None, exclude_spam, exclude_duplicates)
    # testi vuoti o di soli spazi esclusi già qui: non sprecano posti del campione
    ids = db.execute(select(Mention.id).where(*conds, Mention.text.isnot(None),
                                             func.length(func.trim(Mention.text)) > 0)
                     .order_by(Mention.id)).scalars().all()
    n = len(ids)
    chosen = list(ids) if n <= cap else [ids[(i * n) // cap] for i in range(cap)]
    exact = n <= cap
    rows: list[dict] = []
    for start in range(0, len(chosen), _SAMPLE_BLOCK):
        block = chosen[start:start + _SAMPLE_BLOCK]
        stmt = (select(func.substr(Mention.text, 1, SAMPLE_TEXT_CHARS), Mention.channel,
                       func.length(Mention.text) > SAMPLE_TEXT_CHARS)
                .where(Mention.id.in_(block)).order_by(Mention.id))
        for txt, ch, truncated in db.execute(stmt):
            if truncated:
                exact = False
            if txt and txt.strip():
                rows.append({"text": txt, "channel": ch})
    return rows, exact

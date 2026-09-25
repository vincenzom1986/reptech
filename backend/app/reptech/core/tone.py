"""Analisi del tono dei post degli utenti verso l'ente (RF-SOCIAL-QUAL-001) — sorgente unica.

DEFINIZIONE. Il *tono* è l'atteggiamento comunicativo ed emotivo con cui l'autore si rivolge
all'ente (COME lo dice), distinto dalla polarità del sentiment (COSA pensa dell'ente). Due post
entrambi "negativi" possono avere toni diversi — esasperazione per un'attesa, rabbia con accuse,
ironia, minaccia di reclamo — e segnalano rischi diversi per la vigilanza di tutela.

TASSONOMIA (`TONES`): 8 toni mutuamente esclusivi; si annota il tono PREVALENTE. Le definizioni
entrano nelle linee guida degli annotatori e nel prompt LLM (`guidelines`, `llm_labeler`): persone e
modello etichettano la stessa cosa, e il golden set misura anche il tono.

DUE PERCORSI, stessa uscita (`ToneResult`: tono, confidenza 0–1, evidenze testuali):
- regole (`detect_tone`, deterministico, sempre disponibile, nessun costo): indizi lessicali e
  tipografici pesati; evidenze = frammenti del testo che hanno fatto scattare le regole;
- LLM (nella stessa chiamata del sentiment): tono + citazione letterale + confidenza dichiarata;
  la citazione è VERIFICATA sul testo (se non c'è, viene scartata e la confidenza dimezzata).

AFFINAMENTO DEL SENTIMENT (`refine_sentiment`, regole dichiarate e tracciate per riga):
- sarcasmo con sentiment neutro o positivo → negativo (lode apparente, critica reale; per il neutro
  serve confidenza ≥ 0,6: un "grazie tante" su un testo che le regole leggono neutro è una critica);
- rabbia o minaccia di azione, con confidenza ≥ 0,6, su un sentiment "negativo" → "fortemente
  negativo" (coerente con la definizione della classe nelle linee guida).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

RULES_VERSION = "tone-rules@v1"

TONE_DEFINITION = (
    "Il tono è l'atteggiamento comunicativo ed emotivo con cui l'autore si rivolge a [ENTE_TARGET] "
    "(come lo dice), distinto dal sentiment (cosa pensa dell'ente). Si annota il tono PREVALENTE, "
    "uno solo, anche quando il sentiment è lo stesso.")

# id → (etichetta, definizione, esempi). L'ordine è anche la priorità a parità di punteggio.
TONES: dict[str, dict] = {
    "minaccia": {
        "label": "Minaccia di azione",
        "definizione": "Annuncia un'escalation: reclamo formale, esposto, ricorso ABF, avvocato, "
                       "denuncia, segnalazione alla Banca d'Italia o alle associazioni, chiusura del rapporto.",
        "esempi": ("Se entro domani non mi restituite i soldi faccio ricorso all'ABF.",
                   "Ho già scritto all'avvocato, [ENTE_TARGET] ne risponderà."),
    },
    "rabbia": {
        "label": "Rabbia / indignazione",
        "definizione": "Collera esplicita: insulti, accuse morali, parole forti, maiuscole o punti "
                       "esclamativi ripetuti.",
        "esempi": ("VERGOGNA [ENTE_TARGET]!!! Siete dei ladri.",
                   "Che schifo di servizio, gente senza vergogna."),
    },
    "sarcasmo": {
        "label": "Sarcasmo / ironia",
        "definizione": "Lode o ringraziamento apparente che veicola una critica: il significato "
                       "inteso è l'opposto delle parole.",
        "esempi": ("Complimenti [ENTE_TARGET], terzo giorno senza app. Bravissimi.",
                   "Grazie tante per avermi bloccato la carta in vacanza, servizio eccellente."),
    },
    "frustrazione": {
        "label": "Frustrazione / esasperazione",
        "definizione": "Stanchezza per un problema che si ripete o si trascina: attese, solleciti "
                       "senza risposta, \"ancora\", \"per l'ennesima volta\".",
        "esempi": ("È la terza volta che scrivo e nessuno risponde, che pazienza.",
                   "Da due settimane aspetto lo sblocco del conto, non se ne può più."),
    },
    "preoccupazione": {
        "label": "Preoccupazione / ansia",
        "definizione": "Timore per le proprie finanze o per le conseguenze di un problema "
                       "(risparmi, pagamenti in scadenza, dati rubati).",
        "esempi": ("Ho paura di aver perso i miei risparmi, cosa devo fare?",
                   "Sono preoccupata: domani scade l'affitto e il conto è bloccato."),
    },
    "richiesta": {
        "label": "Richiesta di aiuto / informazioni",
        "definizione": "Domanda o richiesta di assistenza posta in modo collaborativo, senza "
                       "carica emotiva prevalente.",
        "esempi": ("Buongiorno, come posso sbloccare la carta dall'app?",
                   "Qualcuno sa se [ENTE_TARGET] apre il sabato?"),
    },
    "apprezzamento": {
        "label": "Apprezzamento / gratitudine",
        "definizione": "Ringraziamento sincero, elogio, soddisfazione per un servizio o un aiuto.",
        "esempi": ("Problema risolto in giornata, grazie davvero!",
                   "Personale gentilissimo in filiale, bravi."),
    },
    "neutro": {
        "label": "Neutro / informativo",
        "definizione": "Nessun atteggiamento emotivo riconoscibile: informazioni, constatazioni, notizie.",
        "esempi": ("[ENTE_TARGET] ha aggiornato l'app alla versione 5.",),
    },
}
TONE_IDS = tuple(TONES)
NEUTRAL = "neutro"

# indizi pesati per tono (regex su testo minuscolo; confini di parola)
_CUES: dict[str, list[tuple[str, float]]] = {
    "minaccia": [(r"vi denuncio", 2), (r"denuncia(?:re|rò)?", 1.5), (r"avvocat[oia]", 2), (r"esposto", 2),
                 (r"ricorso(?: all'?)? ?abf|\babf\b", 2), (r"banca d'italia|bankitalia", 1.5),
                 (r"associazion[ei] (?:dei )?consumatori|codacons|altroconsumo", 1.5),
                 (r"chiudo il conto|chiuderò il conto|cambio banca|cambierò banca|porto via i (?:miei )?soldi", 1.5),
                 (r"reclamo formale|diffida|vie legali|carabinieri|polizia postale", 1.5)],
    "rabbia": [(r"vergogn(?:a|atevi|oso|osa)", 2), (r"ladri", 2), (r"truffator[ei]", 2), (r"schifo", 2),
               (r"inaccettabile|indecente|vergognoso|scandalos[oa]|pagliacci|incompetenti", 1.5),
               (r"basta!", 1), (r"siete (?:dei|una|degli) \w+", 1)],
    "frustrazione": [(r"ancora (?:nulla|niente|nessun|bloccat|in attesa|non)", 1.5),
                     (r"per l'ennesima volta|ennesim[oa]|di nuovo|ancora una volta", 1.5),
                     (r"nessuno risponde|non rispondete|non risponde nessuno|nessuna risposta", 1.5),
                     (r"(?:da|sono) (?:giorni|settimane|mesi)|da (?:due|tre|quattro|cinque) (?:giorni|settimane|mesi)", 1),
                     (r"che pazienza|non se ne può più|sono stanc[oa]|esaspera\w*", 1.5),
                     (r"(?:terza|quarta|quinta|decima) volta", 1.5), (r"sto aspettando|ancora aspetto", 1)],
    "preoccupazione": [(r"ho paura|temo|sono preoccupat[oa]|preoccupa", 2), (r"i miei risparmi", 1.5),
                       (r"cosa (?:devo|posso) fare|come faccio (?:ora|adesso)", 1),
                       (r"scade|scadenza|devo pagare|l'affitto|lo stipendio", 1), (r"ansia|disperat[oa]", 1.5)],
    "richiesta": [(r"come (?:posso|faccio|si fa)", 1.5), (r"qualcuno sa", 1.5), (r"potete (?:aiutarmi|dirmi)", 1.5),
                  (r"vorrei (?:sapere|informazioni)|chiedo (?:informazioni|gentilmente)", 1.5),
                  (r"\baiuto\b", 1), (r"buongiorno|salve|gentilmente", 0.5)],
    "apprezzamento": [(r"grazie(?: mille| di cuore| davvero)?", 1), (r"gentilissim[oai]|cortes[ei]", 1.5),
                      (r"ottim[oaie]|eccellente|perfett[oa]|bravissim[ioe]|bravi|bellissim[oa]", 1),
                      (r"complimenti", 1),
                      (r"risolto|sistemato|tutto ok|tutto a posto", 1), (r"consiglio|soddisfatt[oa]", 1)],
}
# segnali di sarcasmo: contano SOLO se nello stesso testo c'è un indizio negativo
_SARCASM_MARKERS = [(r"grazie tante|grazie mille eh|grazie eh", 2), (r"complimenti", 1.5),
                    (r"bravissimi|ma bravi|bravi davvero|bravi eh", 1.5), (r"come sempre|come al solito", 1),
                    (r"ovviamente|naturalmente", 0.5), (r"servizio (?:eccellente|impeccabile|top)|ottimo lavoro", 1.5),
                    (r"🙄|😒|🙃|👏", 1.5)]
_NEGATIVE_CONTEXT = (r"non funziona|bloccat|senza app|nessuno|nessuna risposta|giorn[oi] senza|ancora|disserviz|"
                     r"truff|rubat|addebit|attesa|aspett|down|errore|problem|ritardo|chiuso|persi|perso")

_COMPILED = {t: [(re.compile(r"(?<!\w)(?:" + p + r")(?!\w)" if not p.startswith("🙄") else p), w) for p, w in cues]
             for t, cues in _CUES.items()}
_SARC = [(re.compile(r"(?<!\w)(?:" + p + r")(?!\w)" if not p.startswith("🙄") else p), w) for p, w in _SARCASM_MARKERS]
_NEG_CTX = re.compile(r"(?<!\w)(?:" + _NEGATIVE_CONTEXT + r")")
_CAPS_WORD = re.compile(r"\b[A-ZÀ-Ý]{4,}\b")
_MASKS = ("ENTE_TARGET", "ENTE_ALTRO")


@dataclass(frozen=True)
class ToneResult:
    tone: str
    confidence: float
    evidence: tuple[str, ...] = ()
    source: str = RULES_VERSION
    scores: dict = field(default_factory=dict, compare=False)


def normalize_tone(value) -> str | None:
    """Accetta id o etichetta (anche parziale, es. "rabbia", "Sarcasmo / ironia")."""
    s = " ".join(str(value or "").strip().lower().replace("_", " ").split())
    if not s:
        return None
    if s in TONES:
        return s
    for tid, d in TONES.items():
        lab = d["label"].lower()
        if s == lab or s in [p.strip() for p in lab.split("/")]:
            return tid
    return None


def _hits(pattern_list, text_low: str, original: str):
    score, ev = 0.0, []
    for rx, w in pattern_list:
        for m in rx.finditer(text_low):
            score += w
            ev.append(original[m.start():m.end()])
    return score, ev


def detect_tone(text: str | None) -> ToneResult:
    """Tono prevalente con le regole. Confidenza = forza dell'indizio × margine sugli altri toni:
    min(0,95, 0,45 + 0,15·min(punteggio, 3)) × punteggio / somma dei punteggi."""
    original = text or ""
    low = original.lower()
    scores: dict[str, float] = {}
    evidence: dict[str, list[str]] = {}
    for tone, cues in _COMPILED.items():
        s, ev = _hits(cues, low, original)
        if s:
            scores[tone], evidence[tone] = s, ev
    caps = [w for w in _CAPS_WORD.findall(original) if w not in _MASKS]
    if len(caps) >= 2 or (caps and "!!" in original):
        scores["rabbia"] = scores.get("rabbia", 0) + 1.5
        evidence.setdefault("rabbia", []).append(" ".join(caps[:3]))
    if "!!" in original and scores:
        top = max(scores, key=scores.get)
        if top in ("rabbia", "frustrazione", "minaccia"):
            scores[top] += 0.5
            evidence[top].append("!!")
    neg = _NEG_CTX.search(low)
    s, ev = _hits(_SARC, low, original)
    if s and neg:
        scores["sarcasmo"] = s + 1.0
        end = neg.end() + len(re.match(r"[\w']*", original[neg.end():]).group(0))
        evidence["sarcasmo"] = ev + [original[neg.start():end]]
        # la lode apparente non è apprezzamento
        scores.pop("apprezzamento", None)
    elif "?" in original and scores.get("richiesta", 0) == 0 and not any(scores.values()):
        scores["richiesta"], evidence["richiesta"] = 0.5, ["?"]
    if not scores:
        return ToneResult(NEUTRAL, 0.5, (), RULES_VERSION, {})
    order = {t: i for i, t in enumerate(TONE_IDS)}
    best = max(scores, key=lambda t: (scores[t], -order[t]))
    top, total = scores[best], sum(scores.values())
    conf = min(0.95, 0.45 + 0.15 * min(top, 3.0)) * (top / total)
    ev = tuple(dict.fromkeys(e for e in evidence[best] if e))[:5]
    return ToneResult(best, round(conf, 2), ev, RULES_VERSION, {k: round(v, 2) for k, v in scores.items()})


def verify_quote(quote: str | None, text: str | None) -> bool:
    """La citazione dell'LLM deve comparire nel testo (spazi e maiuscole normalizzati)."""
    if not quote or not text:
        return False
    norm = lambda x: " ".join(x.lower().split())  # noqa: E731
    return norm(quote) in norm(text)


def from_llm(tone, quote, confidence, text: str | None, version: str) -> ToneResult | None:
    """Tono proposto dall'LLM → ToneResult verificato; None se il tono non è valido."""
    tid = normalize_tone(tone)
    if tid is None:
        return None
    try:
        conf = max(0.0, min(1.0, float(confidence)))
    except (TypeError, ValueError):
        conf = 0.6
    if quote and not verify_quote(str(quote), text):
        return ToneResult(tid, round(conf * 0.5, 2), (), version, {"citazione_non_trovata": 1})
    return ToneResult(tid, round(conf, 2), (str(quote)[:200],) if quote else (), version, {})


POSITIVE = ("positivo", "fortemente positivo")
REFINE_MIN_CONFIDENCE = 0.6


def refine_sentiment(sentiment: str | None, tone: ToneResult | None) -> tuple[str | None, str | None]:
    """(sentiment affinato, motivo) — motivo None se il tono non cambia il sentiment."""
    if sentiment is None or tone is None:
        return sentiment, None
    if tone.tone == "sarcasmo" and (sentiment in POSITIVE or (
            sentiment == "neutro" and tone.confidence >= REFINE_MIN_CONFIDENCE)):
        return "negativo", "tono sarcastico: lode apparente, critica reale"
    if (tone.tone in ("rabbia", "minaccia") and sentiment == "negativo"
            and tone.confidence >= REFINE_MIN_CONFIDENCE):
        return "fortemente negativo", f"tono di {TONES[tone.tone]['label'].lower()}"
    return sentiment, None


def tone_for(label, masked_text: str | None, source_type: str, version: str | None = None) -> ToneResult | None:
    """Tono di un contenuto classificato: dall'LLM se l'ha proposto (citazione verificata), altrimenti
    dalle regole. Solo post (gli articoli di stampa non hanno un "tono verso l'ente" dell'autore)."""
    if source_type != "post":
        return None
    llm = getattr(label, "tone", None)
    if llm:
        r = from_llm(llm, getattr(label, "tone_evidence", None), getattr(label, "tone_confidence", None),
                     masked_text, f"llm:{version or 'modello'}")
        if r is not None:
            return r
    return detect_tone(masked_text)


# --- validazione (RF-SOCIAL-QUAL-001: "evidenze di validazione e affidabilità") ----------------

CONFIDENCE_BANDS = ((0.0, 0.5), (0.5, 0.7), (0.7, 0.85), (0.85, 1.01))


def evaluate_tone(gold: list[str], pred: list[str | None], confidence: list[float | None] | None = None) -> dict:
    """Accuratezza, macro-F1, P/R/F1 per tono, matrice di confusione e CALIBRAZIONE (accuratezza per
    fascia di confidenza: una confidenza alta deve corrispondere a un'accuratezza alta)."""
    pairs = [(g, p or NEUTRAL, (confidence or [None] * len(gold))[i]) for i, (g, p) in enumerate(zip(gold, pred)) if g]
    if not pairs:
        return {}
    n = len(pairs)
    labels = [t for t in TONE_IDS if any(g == t or p == t for g, p, _ in pairs)]
    per = []
    for t in labels:
        tp = sum(1 for g, p, _ in pairs if g == t and p == t)
        fp = sum(1 for g, p, _ in pairs if g != t and p == t)
        fn = sum(1 for g, p, _ in pairs if g == t and p != t)
        prec = 100.0 * tp / (tp + fp) if tp + fp else 0.0
        rec = 100.0 * tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
        per.append({"tone": t, "label": TONES[t]["label"], "support": tp + fn, "precision": round(prec, 1),
                    "recall": round(rec, 1), "f1": round(f1, 1)})
    bands = []
    for lo, hi in CONFIDENCE_BANDS:
        sel = [(g, p) for g, p, c in pairs if c is not None and lo <= c < hi]
        if sel:
            bands.append({"from": lo, "to": min(hi, 1.0), "n": len(sel),
                          "accuracy": round(100.0 * sum(g == p for g, p in sel) / len(sel), 1)})
    conf = {}
    for g, p, _ in pairs:
        conf[(g, p)] = conf.get((g, p), 0) + 1
    return {"n": n, "accuracy": round(100.0 * sum(g == p for g, p, _ in pairs) / n, 1),
            "macro_f1": round(sum(x["f1"] for x in per) / len(per), 1) if per else 0.0,
            "per_tone": per, "calibration": bands,
            "confusion": [{"gold": g, "pred": p, "n": c} for (g, p), c in sorted(conf.items())]}

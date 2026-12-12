"""Prompt e parsing dell'etichettatore LLM RepTech (sorgente unica per distillazione in ml/ e per
il backend `llm` dell'applicazione).

Il prompt include alla lettera le linee guida degli annotatori (`guidelines`) e chiede, nella stessa
risposta, la classe di sentiment e uno score tra -1 e 1 dentro l'intervallo della classe. Lavora sul testo
MASCHERATO: il modello vede [ENTE_TARGET]/[ENTE_ALTRO], mai i nomi reali. Cambiare il testo del prompt
⇒ incrementare PROMPT_VERSION.

`parse_response` è duck-typed sugli elementi del batch: servono gli attributi `uid` e `source_type`.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass

from app.reptech.core import guidelines as g
from app.reptech.core.dictionaries import Topic
from app.reptech.core import tone as tn
from app.reptech.core.labels import CLASS_BOUNDS, SENTIMENT_CLASSES, normalize_label, valid_probs, valid_score

# v2: tono con citazione e confidenza (RF-SOCIAL-QUAL-001)
# v3: score continuo tra -1 e 1 insieme alla classe (RF-SOCIAL-OBB-010)
PROMPT_VERSION = "v3"
MAX_TEXT_CHARS = 1500


def _num(x: float) -> str:
    return f"{x:g}"


def score_ranges() -> str:
    """Intervalli di score delle cinque classi, da `CLASS_BOUNDS`, uno per riga."""
    rows = []
    for c in SENTIMENT_CLASSES:
        lo, hi, lo_inc, hi_inc = CLASS_BOUNDS[c]
        rows.append(f"- \"{c}\": da {_num(lo)}{'' if lo_inc else ' (escluso)'} a {_num(hi)}{'' if hi_inc else ' (escluso)'}")
    return "\n".join(rows)


def system_prompt(topics: list[Topic]) -> str:
    classes = "\n".join(f"- \"{c}\": {g.SENTIMENT_DEFINITIONS[c]['definizione']}" for c in SENTIMENT_CLASSES)
    principles = "\n".join(f"- {p}" for p in g.GENERAL_PRINCIPLES)
    topic_rules = "\n".join(f"- {r}" for r in g.TOPIC_RULES)
    topic_list = "\n".join(f"- {t.id}: {t.name} — {t.description}" for t in topics)
    tones = "\n".join(f"- \"{tid}\": {d['definizione']}" for tid, d in tn.TONES.items())
    return (
        "Sei un analista della vigilanza di tutela della clientela bancaria. Annoti testi italiani "
        "(post social, recensioni, articoli) che riguardano intermediari finanziari.\n\n"
        f"PRINCIPI:\n{principles}\n\n"
        f"SENTIMENT VERSO [ENTE_TARGET] (una di 5 classi):\n{classes}\n\n"
        "SCORE: oltre alla classe indica uno score numerico tra -1 (massimamente negativo) e 1 "
        "(massimamente positivo) che gradua l'intensità DENTRO la classe scelta. Lo score deve cadere "
        f"nell'intervallo della classe:\n{score_ranges()}\n"
        "Scegli prima la classe, poi lo score nel suo intervallo: più il giudizio è netto, più lo score si "
        "allontana da 0; un testo al limite tra due classi ha uno score vicino al bordo. Usa due decimali "
        "per i post (fonte=post) e un decimale per gli articoli (fonte=news).\n\n"
        f"INTERLOCUZIONE: {g.INTERLOCUTION_DEFINITION['definizione']} "
        "Per gli articoli di stampa (fonte=news) usa null.\n\n"
        f"TOPIC (dal dizionario; primo = primario, max 3):\n{topic_rules}\n{topic_list}\n\n"
        f"TONO (solo fonte=post, altrimenti null). {tn.TONE_DEFINITION}\n{tones}\n"
        "tone_evidence = la parola o frase del testo, copiata ALLA LETTERA, che più giustifica il tono; "
        "tone_confidence = quanto sei sicuro del tono, da 0 a 1.\n\n"
        "Rispondi SOLO con un array JSON, un oggetto per testo, nell'ordine dei testi:\n"
        '[{"i": 1, "sentiment": "<classe>", "score": 0.0, "rationale": "<max 20 parole>", '
        '"topics": ["<id>", ...], "interlocution": true|false|null, '
        '"tone": "<id tono>"|null, "tone_evidence": "<citazione>", "tone_confidence": 0.0}]'
    )


def user_prompt(items: list[tuple[str, str]]) -> str:
    """items: (fonte, testo mascherato)."""
    payload = [{"i": i, "fonte": src, "testo": text[:MAX_TEXT_CHARS]}
               for i, (src, text) in enumerate(items, 1)]
    return json.dumps(payload, ensure_ascii=False)


def build_messages(items: list[tuple[str, str]], topics: list[Topic]) -> list[dict]:
    return [{"role": "system", "content": system_prompt(topics)},
            {"role": "user", "content": user_prompt(items)}]


@dataclass
class LabelItem:
    """Elemento minimo da etichettare (l'app non usa CorpusRecord)."""
    uid: str
    source_type: str
    text_masked: str


_NONE_TOPICS = {"", "nessuno", "none", "null", "__none__"}


@dataclass
class Label:
    uid: str
    labeler: str
    prompt_version: str
    sentiment: str | None
    rationale: str | None
    topics: tuple[str, ...]
    interlocution: bool | None
    tone: str | None = None
    tone_evidence: str | None = None
    tone_confidence: float | None = None
    # score proposto dal modello insieme alla classe (None se assente o non valido) e, per i
    # classificatori che le hanno, probabilità delle cinque classi nell'ordine di SENTIMENT_CLASSES
    score: float | None = None
    probs: tuple[float, ...] | None = None



def _first_json_array(out: str):
    dec = json.JSONDecoder()
    for m in re.finditer(r"\[", out or ""):
        try:
            value, _ = dec.raw_decode(out, m.start())
        except json.JSONDecodeError:
            continue
        if isinstance(value, list):
            return value
    return None


def parse_response(out: str, batch: list, topics: list[Topic],
                   labeler: str) -> list[Label | None]:
    arr = _first_json_array(out)
    n = len(batch)
    if not isinstance(arr, list):
        return [None] * n
    known = {t.id for t in topics}
    by_i: dict[int, dict] = {}
    for obj in arr:
        if isinstance(obj, dict) and isinstance(obj.get("i"), int) and 1 <= obj["i"] <= n:
            by_i.setdefault(obj["i"], obj)
    if not by_i and len(arr) == n and all(isinstance(o, dict) for o in arr):
        by_i = {i: o for i, o in enumerate(arr, 1)}            # tollera l'assenza di "i"
    labels: list[Label | None] = []
    for i, rec in enumerate(batch, 1):
        obj = by_i.get(i)
        try:
            sentiment = normalize_label(str(obj["sentiment"])) if obj else None
        except (ValueError, KeyError):
            sentiment = None
        if obj is None or sentiment is None:
            labels.append(None)
            continue
        raw_topics = obj.get("topics") or []
        if isinstance(raw_topics, str):
            raw_topics = [raw_topics]
        tps = tuple(dict.fromkeys(
            t for t in (str(x).strip() for x in raw_topics) if t in known and t not in _NONE_TOPICS))
        inter = obj.get("interlocution")
        inter = inter if isinstance(inter, bool) and rec.source_type == "post" else None
        rationale = obj.get("rationale")
        tone = tn.normalize_tone(obj.get("tone")) if rec.source_type == "post" else None
        conf = obj.get("tone_confidence")
        labels.append(Label(uid=rec.uid, labeler=labeler, prompt_version=PROMPT_VERSION,
                            sentiment=sentiment, rationale=str(rationale)[:300] if rationale else None,
                            topics=tps[:3], interlocution=inter, tone=tone,
                            tone_evidence=str(obj.get("tone_evidence"))[:200] if tone and obj.get("tone_evidence") else None,
                            tone_confidence=conf if tone and isinstance(conf, (int, float)) else None,
                            # score assente, non numerico o fuori da [-1, 1]: resta la classe, senza score
                            score=valid_score(obj.get("score")), probs=valid_probs(obj.get("probs"))))
    return labels

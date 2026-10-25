from typing import Protocol

from app.ingest.ai.llm import complete

_MAX_SAMPLE = 60      # numero massimo di testi nel prompt
_MAX_TEXT_CHARS = 400  # troncamento per singolo testo


class PeakSummaryGenerator(Protocol):
    def generate(self, *, theme: str | None, mentions: list[dict],
                 model: str | None = None, db=None, org_id=None, polarity: str | None = None) -> str: ...


def build_peak_messages(theme: str | None, mentions: list[dict], polarity: str | None = None) -> list[dict]:
    seen: set[str] = set()
    texts: list[str] = []
    for m in mentions:
        t = (m.get("text") or "").strip()
        if not t:
            continue
        key = t[:120].lower()
        if key in seen:
            continue
        seen.add(key)
        texts.append(t[:_MAX_TEXT_CHARS])
        if len(texts) >= _MAX_SAMPLE:
            break
    joined = "\n".join(f"- {t}" for t in texts)
    theme_line = f"Tema dominante: {theme}.\n" if theme else ""
    _tail = ("Vai dritto al punto: niente preamboli, niente elenco, niente meta-commenti. "
             "Ignora spam e messaggi puramente promozionali. Massimo ~45 parole.")
    if polarity == "negative":
        system = ("Sei un analista di social/web listening. Spiega in italiano, in 1-2 frasi, "
                  "PERCHÉ questa è la settimana con più conversazioni negative: cosa criticano o "
                  "lamentano gli utenti. " + _tail)
    elif polarity == "positive":
        system = ("Sei un analista di social/web listening. Spiega in italiano, in 1-2 frasi, "
                  "PERCHÉ questa è la settimana con più conversazioni positive: cosa apprezzano o "
                  "lodano gli utenti. " + _tail)
    else:
        system = ("Sei un analista di social/web listening. Riassumi in italiano, in 1-2 frasi, "
                  "DI COSA PARLANO le conversazioni di questa settimana di picco. " + _tail)
    user = f"{theme_line}Esempi di messaggi (campione):\n{joined}"
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


_build_messages = build_peak_messages  # nome storico (test e import esistenti)


class LiteLLMPeakSummaryGenerator:
    def generate(self, *, theme: str | None, mentions: list[dict],
                 model: str | None = None, db=None, org_id=None, polarity: str | None = None) -> str:
        messages = build_peak_messages(theme, mentions, polarity)
        out = complete(messages, model=model, db=db, org_id=org_id)
        return (out or "").strip()


class FakePeakSummaryGenerator:
    def generate(self, *, theme: str | None, mentions: list[dict],
                 model: str | None = None, db=None, org_id=None, polarity: str | None = None) -> str:
        return f"[fake] Sintesi del picco · tema={theme} · polarity={polarity} · n={len(mentions)}"


def get_peak_summary_generator() -> PeakSummaryGenerator:
    return LiteLLMPeakSummaryGenerator()

from __future__ import annotations
import re
from collections import Counter

_BANDS = ["18-24", "25-34", "35-44", "45-54", "55+"]

# canale (lowercase) -> (banda, peso base). I canali news NON compaiono → prior None.
_CHANNEL_PRIOR: dict[str, tuple[str, float]] = {
    "tiktok": ("18-24", 0.55),
    "instagram": ("25-34", 0.45),
    "reddit": ("25-34", 0.40),
    "twitter": ("25-34", 0.35),
    "x": ("25-34", 0.35),
    "bluesky": ("25-34", 0.35),
    "youtube": ("25-34", 0.30),
    "vk": ("25-34", 0.30),
    "linkedin": ("35-44", 0.45),
    "facebook": ("45-54", 0.45),
}
SOCIAL_CHANNELS: set[str] = set(_CHANNEL_PRIOR)

# keyword (IT, lowercase, word-boundary) -> banda votata. Peso fisso per match.
_KEYWORDS: dict[str, set[str]] = {
    "18-24": {"maturità", "liceo", "erasmus", "matricola", "superiori", "cringe", "raga"},
    "25-34": {"mutuo", "laurea", "tesi", "primo lavoro", "coinquilino", "coinquilina", "tirocinio"},
    "35-44": {"figli", "asilo", "nido", "pediatra", "materna", "mio figlio", "mia figlia"},
    "55+": {"pensione", "nipoti", "nipotini", "previdenza", "badante"},
}
_KW_WEIGHT = 0.5

# regex word-boundary precompilate per keyword (unicode-aware)
_KW_RE: dict[str, list[re.Pattern]] = {
    band: [re.compile(r"(?<!\w)" + re.escape(kw) + r"(?!\w)", re.IGNORECASE) for kw in kws]
    for band, kws in _KEYWORDS.items()
}


def estimate_age(channel: str | None, text: str | None) -> tuple[str | None, float]:
    """(banda, confidenza) da UN canale + testo. None se news/ignoto e nessuna keyword."""
    ch = (channel or "").strip().lower()
    prior = _CHANNEL_PRIOR.get(ch)
    nt = text or ""
    votes = {b: 0.0 for b in _BANDS}
    n_kw = 0
    for band, patterns in _KW_RE.items():
        for p in patterns:
            if p.search(nt):
                votes[band] += _KW_WEIGHT
                n_kw += 1
    if n_kw == 0:
        # nessun segnale linguistico: vale solo il prior di canale
        if prior is None:
            return None, 0.0
        return prior[0], round(prior[1], 2)
    if prior is not None:
        votes[prior[0]] += prior[1]
    total = sum(votes.values())
    # argmax deterministico: primo max scorrendo _BANDS (giovane su parità)
    band = max(_BANDS, key=lambda b: votes[b]) if total > 0 else None
    if band is None or votes[band] <= 0:
        return None, 0.0
    conf = round(min(0.9, max(0.2, votes[band] / total)), 2)
    return band, conf


def estimate_age_for_author(rows) -> tuple[str | None, float]:
    """rows: iterable di (channel, text). Canale dominante + testo aggregato (cap 5000)."""
    rows = list(rows)
    channels = [(c or "").strip().lower() for c, _ in rows if c]
    dominant = Counter(channels).most_common(1)[0][0] if channels else None
    text = " ".join(t for _, t in rows if t)[:5000]
    return estimate_age(dominant, text)

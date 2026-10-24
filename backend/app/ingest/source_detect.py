"""Deterministic detection of the tool an export comes from, based on its column names."""

from __future__ import annotations

import re
from typing import Iterable

_SIGNATURES: dict[str, frozenset[str]] = {
    # Mention Data Export (Title Case) and API payload (camelCase)
    "brandwatch": frozenset({
        "pagetype", "pagetypename", "queryname", "queryid", "resourceid",
        "snippet", "fulltext", "reachestimate", "mentiondataexport",
    }),
    # Conversation Stream Distribution
    "sprinklr": frozenset({
        "universalmessageid", "parentuniversalmessageid", "socialnetwork",
        "senderscreenname", "senderfollowerscount", "permalink", "mediatypelist",
        "conversationid", "senderinfluencerscore",
    }),
    # TikTok (clockworks) and LinkedIn actors, flattened with dot notation
    "apify": frozenset({
        "authormeta", "webvideourl", "diggcount", "playcount", "createtimeiso",
        "searchquery", "commentary", "postedat", "actor", "linkedinurl", "shareurn",
    }),
}
_MIN_MATCHES = 2


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def _tokens(headers: Iterable[str]) -> set[str]:
    out: set[str] = set()
    for h in headers:
        if not isinstance(h, str):
            continue
        out.add(_norm(h))
        if "." in h:
            out.add(_norm(h.split(".", 1)[0]))
    return out


def detect_source_tool(headers: Iterable[str]) -> str | None:
    """Return 'brandwatch' | 'sprinklr' | 'apify' or None when no tool is recognisable.

    A tool wins when at least two of its signature columns are present and it
    scores strictly higher than every other tool.
    """
    tokens = _tokens(headers)
    scores = {tool: len(tokens & sig) for tool, sig in _SIGNATURES.items()}
    best = max(scores, key=scores.get)
    best_score = scores[best]
    if best_score < _MIN_MATCHES:
        return None
    if sum(1 for s in scores.values() if s == best_score) > 1:
        return None
    return best

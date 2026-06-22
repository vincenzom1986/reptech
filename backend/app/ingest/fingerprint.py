from __future__ import annotations

import hashlib
import re

_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def normalize_header(header: str) -> str:
    lowered = str(header).strip().lower()
    spaced = _NON_ALNUM.sub(" ", lowered)
    return " ".join(spaced.split())


def fingerprint(headers: list[str]) -> str:
    normalized = sorted({normalize_header(h) for h in headers if normalize_header(h)})
    joined = "|".join(normalized)
    return hashlib.sha1(joined.encode("utf-8")).hexdigest()

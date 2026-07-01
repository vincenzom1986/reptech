"""Cache LRU in-memory (per-processo) per risultati analitici costosi.

Zero rischio parity: memorizza l'output esatto; la chiave include versioni di
tassonomia/dati così ingest o rigenerazione temi la invalidano naturalmente.
"""
from __future__ import annotations

from collections import OrderedDict
from threading import Lock

_CACHE: "OrderedDict[tuple, dict]" = OrderedDict()
_LOCK = Lock()
_MAXSIZE = 32


def get(key: tuple) -> dict | None:
    with _LOCK:
        if key in _CACHE:
            _CACHE.move_to_end(key)
            return _CACHE[key]
    return None


def put(key: tuple, value: dict) -> None:
    with _LOCK:
        _CACHE[key] = value
        _CACHE.move_to_end(key)
        while len(_CACHE) > _MAXSIZE:
            _CACHE.popitem(last=False)


def clear() -> None:
    with _LOCK:
        _CACHE.clear()

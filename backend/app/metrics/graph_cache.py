"""Cache LRU in-memory (per-processo) per risultati analitici costosi.

Zero rischio parity: memorizza l'output esatto; la chiave include versioni di
dati/tassonomia/config così ingest, rigenerazione temi o modifiche config la
invalidano naturalmente. Tre istanze: `graph` (rete dei temi, API modulo
retro-compat), `panels` (pannelli dashboard), `brand_ids` (liste id brand).
"""
from __future__ import annotations

from collections import OrderedDict
from threading import Lock


class LruCache:
    def __init__(self, maxsize: int) -> None:
        self._cache: "OrderedDict[tuple, dict]" = OrderedDict()
        self._lock = Lock()
        self._maxsize = maxsize

    def get(self, key: tuple) -> dict | None:
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                return self._cache[key]
        return None

    def put(self, key: tuple, value: dict) -> None:
        with self._lock:
            self._cache[key] = value
            self._cache.move_to_end(key)
            while len(self._cache) > self._maxsize:
                self._cache.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._cache.clear()


_MAXSIZE = 32  # preservato: i test esistenti lo referenziano

graph = LruCache(_MAXSIZE)
# 256: il warmer scalda ~10 pannelli per progetto (+ varianti brand) per TUTTI i
# progetti; con 64 l'entry /themes di un progetto veniva sfrattata dai pannelli
# degli altri → ricalcolo ~55s a ogni visita cold. 256 copre molti progetti ×
# pannelli × combinazioni di filtro utente. Ogni entry è l'output già serializzato.
panels = LruCache(256)
brand_ids = LruCache(16)
# Campione limitato di testi per i temi manuali (suggerimenti + anteprima): 2 voci al massimo
# sulla VM da 3,6 GB; una voce sopra _SAMPLE_CACHE_MAX_BYTES (theme_manual) non entra in cache.
# Valore = {"rows": [{id, text}], "exact": bool}.
theme_sample = LruCache(2)


# API modulo storica (rete dei temi): delega all'istanza `graph`.
def get(key: tuple) -> dict | None:
    return graph.get(key)


def put(key: tuple, value: dict) -> None:
    graph.put(key, value)


def clear() -> None:
    graph.clear()

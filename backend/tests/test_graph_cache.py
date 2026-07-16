from app.metrics import graph_cache


def test_get_missing_returns_none():
    graph_cache.clear()
    assert graph_cache.get(("x",)) is None


def test_put_then_get():
    graph_cache.clear()
    graph_cache.put(("k",), {"v": 1})
    assert graph_cache.get(("k",)) == {"v": 1}


def test_distinct_keys_isolated():
    graph_cache.clear()
    graph_cache.put(("a",), {"v": "a"})
    graph_cache.put(("b",), {"v": "b"})
    assert graph_cache.get(("a",)) == {"v": "a"}
    assert graph_cache.get(("b",)) == {"v": "b"}


def test_lru_eviction_beyond_maxsize():
    graph_cache.clear()
    for i in range(graph_cache._MAXSIZE + 5):
        graph_cache.put((i,), {"v": i})
    assert graph_cache.get((0,)) is None                       # le più vecchie evinte
    assert graph_cache.get((graph_cache._MAXSIZE + 4,)) == {"v": graph_cache._MAXSIZE + 4}


def test_get_protects_from_eviction():
    graph_cache.clear()
    for i in range(graph_cache._MAXSIZE):                       # riempie 0..maxsize-1
        graph_cache.put((i,), {"v": i})
    graph_cache.get((0,))                                       # tocca 0 → diventa più recente
    graph_cache.put(("new",), {"v": "new"})                    # sfora → evince (1), non (0)
    assert graph_cache.get((0,)) == {"v": 0}
    assert graph_cache.get((1,)) is None


def test_instances_are_isolated():
    graph_cache.panels.clear()
    graph_cache.brand_ids.clear()
    graph_cache.clear()
    graph_cache.panels.put(("k",), {"v": "panel"})
    graph_cache.brand_ids.put(("k",), {"v": "brand"})
    assert graph_cache.get(("k",)) is None            # istanza graph non contaminata
    assert graph_cache.panels.get(("k",)) == {"v": "panel"}
    assert graph_cache.brand_ids.get(("k",)) == {"v": "brand"}


def test_instance_eviction_respects_own_maxsize():
    graph_cache.brand_ids.clear()
    for i in range(16 + 3):
        graph_cache.brand_ids.put((i,), {"v": i})
    assert graph_cache.brand_ids.get((0,)) is None
    assert graph_cache.brand_ids.get((18,)) == {"v": 18}


def test_instance_get_protects_from_eviction():
    graph_cache.panels.clear()
    n = graph_cache.panels._maxsize                             # size-agnostico
    for i in range(n):
        graph_cache.panels.put((i,), {"v": i})
    graph_cache.panels.get((0,))                                # protegge 0 (move_to_end)
    graph_cache.panels.put(("new",), {"v": "new"})              # supera maxsize → sfratta il LRU
    assert graph_cache.panels.get((0,)) == {"v": 0}             # protetto dal get
    assert graph_cache.panels.get((1,)) is None                # era il LRU → sfrattato

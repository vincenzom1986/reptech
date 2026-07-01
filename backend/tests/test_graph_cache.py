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

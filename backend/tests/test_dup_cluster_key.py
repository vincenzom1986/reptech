from app.metrics.dedup import dup_cluster_key, norm_text


def test_same_tuple_same_key():
    # stessa coppia (author_norm, norm_text) → stessa key, anche con case/spazi/URL diversi
    a = dup_cluster_key("Promo", "  Compra ORA http://x.it ")
    b = dup_cluster_key("promo", "compra ora @tag")
    assert a == b and isinstance(a, str) and len(a) == 40  # sha1 hex


def test_different_author_different_key():
    assert dup_cluster_key("a", "stesso testo") != dup_cluster_key("b", "stesso testo")


def test_empty_text_is_none():
    assert dup_cluster_key("a", "") is None
    assert dup_cluster_key("a", None) is None
    assert dup_cluster_key("a", "   http://only.url  ") is None  # norm_text svuota → None


def test_none_author_treated_as_empty_string():
    assert dup_cluster_key(None, "ciao") == dup_cluster_key("", "ciao")
    assert dup_cluster_key(None, "ciao") == dup_cluster_key("  ", "ciao")

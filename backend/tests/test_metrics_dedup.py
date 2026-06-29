from app.metrics.dedup import norm_text, mark_duplicates

def test_norm_text():
    assert norm_text("  Ciao  MONDO http://x.it @tag ") == "ciao mondo"

def test_single_author_cluster_marked_all_but_first():
    rows = [{"id": i, "author_handle": "promo", "text": "compra ora sconto"} for i in range(1, 8)]  # 7 copie
    dups = mark_duplicates(rows, min_cluster=5)
    assert dups == {2, 3, 4, 5, 6, 7}   # prima (id=1) tenuta

def test_below_threshold_not_marked():
    rows = [{"id": i, "author_handle": "a", "text": "uguale"} for i in range(1, 4)]  # 3 < 5
    assert mark_duplicates(rows, min_cluster=5) == set()

def test_multi_author_same_text_preserved():
    rows = [{"id": i, "author_handle": f"u{i}", "text": "RT virale uguale"} for i in range(1, 9)]  # 8 autori diversi
    assert mark_duplicates(rows, min_cluster=5) == set()

def test_empty_text_never_marked():
    rows = [{"id": i, "author_handle": "a", "text": ""} for i in range(1, 9)]
    assert mark_duplicates(rows, min_cluster=5) == set()

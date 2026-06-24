from app.metrics.aggregate import interactions, summarize


def test_interactions_sums_components_when_present():
    assert interactions({"likes": 3, "comments": 1, "shares": 2}) == 6


def test_interactions_partial_components_other_none_as_zero():
    # likes presente → usa i componenti; comments/shares None → 0; nessun fallback
    assert interactions({"likes": 5}) == 5


def test_interactions_zero_component_present_no_fallback():
    # likes=0 è PRESENTE (la colonna esiste) → niente fallback all'aggregato
    assert interactions({"likes": 0, "engagement": 99}) == 0


def test_interactions_fallback_to_engagement_when_no_components():
    assert interactions({"engagement": 42}) == 42


def test_interactions_empty_row_is_zero():
    assert interactions({}) == 0.0


def test_summarize_adds_total_interactions_and_keeps_engagement():
    rows = [{"likes": 2, "shares": 1, "engagement": 0}, {"likes": 4}]
    s = summarize(rows)
    assert s["total_interactions"] == 7        # (2+1) + 4
    assert s["total_engagement"] == 0.0        # campo aggregato grezzo INVARIATO


from app.metrics.insights import enriched_top_authors, post_type_breakdown


def test_post_type_breakdown_adds_interactions():
    rows = [
        {"post_type": "reply", "likes": 2, "shares": 1, "sentiment": 0.0},
        {"post_type": "reply", "likes": 4, "sentiment": 0.0},
        {"post_type": "post", "engagement": 10, "sentiment": 1.0},  # no componenti → fallback
    ]
    out = post_type_breakdown(rows)
    reply = next(t for t in out if t["post_type"] == "reply")
    assert reply["interactions_total"] == 7      # (2+1) + 4
    assert reply["interactions_avg"] == 3.5
    post = next(t for t in out if t["post_type"] == "post")
    assert post["interactions_total"] == 10      # fallback all'aggregato


def test_enriched_top_authors_uses_interactions_avg():
    rows = [
        {"author_handle": "@a", "likes": 3, "shares": 1, "sentiment": -1.0},
        {"author_handle": "@a", "likes": 1, "sentiment": -1.0},
    ]
    out = enriched_top_authors(rows)
    a = next(x for x in out if x["author_handle"] == "@a")
    assert a["interactions_avg"] == 2.5          # (4 + 1) / 2
    assert "engagement_avg" not in a

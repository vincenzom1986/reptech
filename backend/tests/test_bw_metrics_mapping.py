"""The Brandwatch API sends reach, followers and interactions under many platform-specific
keys; the normalizer must pick them up instead of leaving the columns empty."""

from app.ingest.sources.brandwatch import normalize_bw_mention


def test_reach_prefers_reach_estimate_then_impressions():
    assert normalize_bw_mention({"reachEstimate": 1500, "impressions": 20})["reach"] == 1500
    assert normalize_bw_mention({"impressions": 20})["reach"] == 20
    assert normalize_bw_mention({"reachEstimate": 0, "impressions": 20})["reach"] == 20
    assert normalize_bw_mention({})["reach"] is None


def test_followers_from_any_platform_then_potential_audience():
    assert normalize_bw_mention({"twitterFollowers": 5000})["author_followers"] == 5000
    assert normalize_bw_mention({"instagramFollowerCount": 800})["author_followers"] == 800
    assert normalize_bw_mention({"blueskyFollowers": 42})["author_followers"] == 42
    assert normalize_bw_mention({"potentialAudience": 9000})["author_followers"] == 9000
    assert normalize_bw_mention({"instagramFollowerCount": 800, "potentialAudience": 9000})["author_followers"] == 800


def test_interactions_generic_then_platform_specific():
    r = normalize_bw_mention({"likes": 10, "comments": 3, "shares": 2, "views": 700})
    assert (r["likes"], r["comments"], r["shares"], r["views"]) == (10, 3, 2, 700)

    r = normalize_bw_mention({"facebookLikes": 50, "facebookComments": 4, "facebookShares": 6})
    assert (r["likes"], r["comments"], r["shares"]) == (50, 4, 6)

    r = normalize_bw_mention({"instagramLikeCount": 120, "instagramCommentCount": 9, "youtubeViews": 3000})
    assert (r["likes"], r["comments"], r["views"]) == (120, 9, 3000)

    r = normalize_bw_mention({"likes": 0, "blueskyLikes": 7, "blueskyReposts": 1})
    assert (r["likes"], r["shares"]) == (7, 1)


def test_missing_or_bad_values_stay_none():
    r = normalize_bw_mention({"likes": None, "comments": "n/a", "shares": "12",
                              "reachEstimate": "inf", "views": float("nan"), "twitterFollowers": True})
    assert r["likes"] is None
    assert r["comments"] is None
    assert r["shares"] == 12
    assert r["reach"] is None
    assert r["views"] is None
    assert r["author_followers"] is None

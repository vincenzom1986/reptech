"""Alias Apify, esenzione demotion complementare, canale da URL."""
import polars as pl

from app.ingest.jsonsrc import flatten_json_records
from app.ingest.mapping import propose_mapping
from app.ingest.normalize import channel_from_url, normalize_dataframe

TIKTOK = [
    {"text": "post uno", "createTimeISO": "2026-06-22T16:22:04.000Z",
     "authorMeta": {"name": "user1", "nickName": "User One", "fans": 100},
     "diggCount": 5, "commentCount": 1, "shareCount": 2, "playCount": 50,
     "webVideoUrl": "https://www.tiktok.com/@user1/video/1", "textLanguage": "it"},
    {"text": "post due", "createTimeISO": "2026-06-23T10:00:00.000Z",
     "authorMeta": {"name": "user2", "nickName": "User Two", "fans": 200},
     "diggCount": 8, "commentCount": 0, "shareCount": 1, "playCount": 80,
     "webVideoUrl": "https://www.tiktok.com/@user2/video/2", "textLanguage": "it"},
]
LINKEDIN = [
    {"type": "post", "content": "post aziendale",
     "author": {"name": "Azienda", "universalName": "azienda-x"},
     "postedAt": {"date": "2026-07-04T10:00:06.000Z"},
     "engagement": {"likes": 29, "comments": 0, "shares": 3},
     "linkedinUrl": "https://www.linkedin.com/posts/azienda-x_1"},
    {"type": "comment", "commentary": "bel post!",
     "actor": {"name": "Mario Rossi"}, "createdAt": "2026-07-05T09:00:00.000Z",
     "engagement": {"likes": 1, "comments": 0, "shares": 0},
     "linkedinUrl": "https://www.linkedin.com/feed/update/2"},
    {"type": "post", "content": "altro post",
     "author": {"name": "Azienda", "universalName": "azienda-x"},
     "postedAt": {"date": "2026-07-06T10:00:00.000Z"},
     "engagement": {"likes": 10, "comments": 1, "shares": 0},
     "linkedinUrl": "https://www.linkedin.com/posts/azienda-x_3"},
    {"type": "comment", "commentary": "non sono d'accordo",
     "actor": {"name": "Luca Bianchi"}, "createdAt": "2026-07-06T11:00:00.000Z",
     "engagement": {"likes": 0, "comments": 0, "shares": 0},
     "linkedinUrl": "https://www.linkedin.com/feed/update/4"},
]


def _proposals(records):
    # NB: propose_mapping ritorna list[ColumnProposal] direttamente (non un
    # MappingResult con .proposals) — adattato rispetto al brief, assert identici.
    df = flatten_json_records(records)
    sample = df.head(5).to_dicts()
    return df, propose_mapping(list(df.columns), sample, template=None, suggester=None), sample


def test_tiktok_aliases_cover_key_fields():
    _, result, _ = _proposals(TIKTOK)
    mapped = {p.canonical_field for p in result if p.canonical_field}
    assert {"text", "published_at", "author_handle", "author_followers",
            "likes", "comments", "shares", "views", "url", "language"} <= mapped


def test_linkedin_complementary_columns_both_mapped():
    _, result, _ = _proposals(LINKEDIN)
    text_cols = [p.column for p in result if p.canonical_field == "text"]
    date_cols = [p.column for p in result if p.canonical_field == "published_at"]
    assert set(text_cols) == {"content", "commentary"}          # NESSUNA demotion
    assert set(date_cols) == {"postedAt.date", "createdAt"}


def test_overlapping_columns_still_demoted():
    # due colonne piene sulle STESSE righe -> demotion invariata (pin template-avvelenati)
    df = pl.DataFrame({"Message": ["a", "b", "c"], "Full Text": ["a lungo", "b lungo", "c lungo"]})
    sample = df.head(5).to_dicts()
    result = propose_mapping(["Message", "Full Text"], sample, template=None, suggester=None)
    text_cols = [p.column for p in result if p.canonical_field == "text"]
    demoted = [p.column for p in result if p.source == "demoted"]
    assert len(text_cols) == 1 and len(demoted) == 1


def test_linkedin_normalize_merges_post_and_comment_rows():
    df, result, _ = _proposals(LINKEDIN)
    mapping = {p.column: p.canonical_field for p in result if p.canonical_field}
    # NB: normalize_dataframe ritorna list[dict] direttamente (nessun tuple
    # rows/errors) — adattato rispetto al brief, assert identici.
    rows = normalize_dataframe(df, mapping)
    texts = [r.get("text") for r in rows]
    assert texts == ["post aziendale", "bel post!", "altro post", "non sono d'accordo"]
    assert all(r.get("published_at") is not None for r in rows)


def test_apify_url_channel_and_missing_sentiment_do_not_trigger_ai_mapping():
    class RecordingSuggester:
        def __init__(self):
            self.called = False

        def suggest(self, headers, sample_rows, unresolved, *, db=None, org_id=None):
            self.called = True
            return {"author.type": "channel"}

    records = [
        {
            "type": "post",
            "content": "post aziendale",
            "author": {"name": "Azienda", "universalName": "azienda-x", "type": "Company"},
            "postedAt": {"date": "2026-07-04T10:00:06.000Z"},
            "engagement": {"likes": 29, "comments": 0, "shares": 3},
            "linkedinUrl": "https://www.linkedin.com/posts/azienda-x_1",
        },
        {
            "type": "comment",
            "commentary": "bel post!",
            "actor": {"name": "Mario Rossi"},
            "createdAt": "2026-07-05T09:00:00.000Z",
            "engagement": {"likes": 1, "comments": 0, "shares": 0},
            "linkedinUrl": "https://www.linkedin.com/feed/update/2",
        },
    ]
    df = flatten_json_records(records)
    sample = df.head(5).to_dicts()
    suggester = RecordingSuggester()

    result = propose_mapping(list(df.columns), sample, template=None, suggester=suggester)

    assert suggester.called is False
    assert not any(p.column == "author.type" and p.canonical_field == "channel" for p in result)
    mapping = {p.column: p.canonical_field for p in result if p.canonical_field}
    rows = normalize_dataframe(df, mapping)
    assert all(r.get("channel") == "LinkedIn" for r in rows)


def test_channel_from_url():
    assert channel_from_url("https://www.tiktok.com/@u/video/1") == "TikTok"
    assert channel_from_url("https://www.linkedin.com/posts/x") == "LinkedIn"
    assert channel_from_url("https://x.com/u/status/1") == "Twitter"
    assert channel_from_url("https://youtu.be/abc") == "YouTube"
    assert channel_from_url("https://example.com/p") is None
    assert channel_from_url(None) is None


def test_channel_fallback_in_normalize():
    df, result, _ = _proposals(TIKTOK)
    mapping = {p.column: p.canonical_field for p in result if p.canonical_field}
    rows = normalize_dataframe(df, mapping)
    assert all(r.get("channel") == "TikTok" for r in rows)      # dedotto dall'url
    # channel già pieno -> intatto
    df2 = pl.DataFrame({"Message": ["ciao"], "Channel": ["Instagram"],
                        "Url": ["https://www.tiktok.com/@u/video/9"]})
    rows2 = normalize_dataframe(df2, {"Message": "text", "Channel": "channel", "Url": "url"})
    assert rows2[0]["channel"] == "Instagram"

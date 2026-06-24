import pytest

from app.ingest.classify_post_type import classify_post_type


@pytest.mark.parametrize("mt,expected", [
    ("X Reply", "reply"),
    ("X Repost", "repost"),
    ("X Update", "post"),
    ("News", "news"),
    ("Facebook Comment", "reply"),
    ("YouTube Video Comment", "reply"),
    ("Instagram Post", "post"),
    ("Reviews Type", "news"),
])
def test_brandwatch_messagetype(mt, expected):
    # "MessageType" (camelCase, no space) deve matchare via fuzzy l'alias "message type"
    assert classify_post_type({"MessageType": mt}) == expected


@pytest.mark.parametrize("mt,expected", [
    ("RETWEET", "repost"),
    ("REPLY", "reply"),
    ("COMMENT", "reply"),
    ("TWEET", "post"),
    ("POST", "post"),
    ("REVIEW", "news"),
])
def test_sprinklr_message_type(mt, expected):
    assert classify_post_type({"Message Type": mt}) == expected


def test_rt_prefix_is_repost():
    assert classify_post_type({"Type": "RT @foo bar"}) == "repost"


def test_parent_id_fallback_is_reply():
    # nessuna colonna-tipo, ma presenza di un parent id non vuoto
    assert classify_post_type({"ParentUniversalMessageId": "abc123", "Foo": "bar"}) == "reply"


def test_channel_fallback_is_news():
    assert classify_post_type({"Foo": "bar"}, channel="WEB") == "news"


def test_unknown_when_no_signal():
    assert classify_post_type({"Foo": "bar"}, channel="TWITTER") == "unknown"


def test_empty_type_value_ignored_then_fallback():
    # colonna-tipo presente ma vuota → non conta; cade nel fallback
    assert classify_post_type({"Message Type": "", "ParentPostId": "x"}) == "reply"

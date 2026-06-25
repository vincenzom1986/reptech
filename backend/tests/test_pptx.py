import io

from pptx import Presentation

from app.exports.pptx import build_deck
from app.metrics.indices import DEFAULT_INDEX_CONFIG

ROWS = [
    {"author_handle": "@joe", "text": "love it", "channel": "x", "sentiment": 1.0, "reach": 100,
     "likes": 3, "post_type": "post", "published_at": "2026-05-01T00:00:00+00:00"},
    {"author_handle": "@ann", "text": "hate it", "channel": "web", "sentiment": -1.0, "reach": 50,
     "post_type": "reply", "published_at": "2026-05-08T00:00:00+00:00"},
]
PERIOD = {"from": "2026-05-01", "to": "2026-05-31", "channel": None}
TAXONOMY = [{"id": "amore", "name": "Amore", "description": "", "keywords": ["love"]}]
INSIGHT = {"summary": "Sintesi", "themes": [{"title": "T", "detail": "d"}], "anomalies": [],
           "recommendations": [{"title": "R", "detail": "fai X"}], "caveats": []}


def _slides(data: bytes) -> int:
    return len(Presentation(io.BytesIO(data)).slides)


def test_build_deck_full_is_valid_pptx_with_9_slides():
    data = build_deck(ROWS, DEFAULT_INDEX_CONFIG, "Progetto X", PERIOD, insight=INSIGHT, taxonomy=TAXONOMY)
    assert isinstance(data, bytes) and len(data) > 0
    assert _slides(data) == 9  # title+kpi+sentiment+volume+canali+indici+temi+top autori+insight


def test_build_deck_without_conditionals_has_7_slides():
    data = build_deck(ROWS, DEFAULT_INDEX_CONFIG, "Progetto X", PERIOD)
    assert _slides(data) == 7  # niente temi (no taxonomy) né insight


def test_build_deck_empty_rows_is_minimal():
    data = build_deck([], DEFAULT_INDEX_CONFIG, "Vuoto", PERIOD)
    assert _slides(data) == 2  # title + nota "Nessun dato"

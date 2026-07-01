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

# righe con country/gender valorizzati (copertura 100%) → geo/demo presenti
GEO_ROWS = [
    {**ROWS[0], "country": "Italy", "gender": "M"},
    {**ROWS[1], "country": "Italy", "gender": "F"},
]


def _slides(data: bytes) -> int:
    return len(Presentation(io.BytesIO(data)).slides)


def _titles(data: bytes) -> list[str]:
    prs = Presentation(io.BytesIO(data))
    out = []
    for sl in prs.slides:
        for sh in sl.shapes:
            if sh.has_text_frame and sh.text_frame.text:
                out.append(sh.text_frame.text.split("\n")[0])
                break
    return out


def test_build_deck_full_has_14_slides_with_new_panels():
    data = build_deck(ROWS, DEFAULT_INDEX_CONFIG, "Progetto X", PERIOD, insight=INSIGHT, taxonomy=TAXONOMY)
    assert isinstance(data, bytes) and len(data) > 0
    assert _slides(data) == 14  # 9 originali + 5 nuove incondizionate (geo/demo omesse: no country/gender)
    titles = _titles(data)
    for t in ["Sentiment nel tempo", "Interazioni nel tempo", "Domini", "Tipo media", "Top influencer per impatto"]:
        assert t in titles, f"slide mancante: {t}"
    assert "Geo · Paese" not in titles and "Demografia · Genere" not in titles


def test_build_deck_without_conditionals_has_12_slides():
    data = build_deck(ROWS, DEFAULT_INDEX_CONFIG, "Progetto X", PERIOD)
    assert _slides(data) == 12  # niente temi/insight; geo/demo omesse


def test_build_deck_empty_rows_is_minimal():
    data = build_deck([], DEFAULT_INDEX_CONFIG, "Vuoto", PERIOD)
    assert _slides(data) == 2  # title + nota "Nessun dato"


def test_geo_demo_slides_present_when_coverage_ok():
    data = build_deck(GEO_ROWS, DEFAULT_INDEX_CONFIG, "P", PERIOD)
    titles = _titles(data)
    assert "Geo · Paese" in titles and "Demografia · Genere" in titles
    assert _slides(data) == 14  # 12 senza-condizionali + 2 gated geo/demo

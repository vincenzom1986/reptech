from sqlalchemy.orm import sessionmaker

from app.models import Project, ProjectThemes


def test_project_themes_roundtrip(db_engine):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P"); s.add(p); s.flush()
        s.add(ProjectThemes(
            project_id=p.id,
            themes=[{"id": "a", "name": "A", "description": "", "keywords": ["x"]}],
            sample_size=3, model="m",
        ))
        s.commit()
        row = s.query(ProjectThemes).filter_by(project_id=p.id).one()
        assert row.themes[0]["name"] == "A"
        assert row.sample_size == 3


from app.metrics.themes import assign_themes, theme_breakdown

TAX = [
    {"id": "consegne", "name": "Consegne", "description": "", "keywords": ["consegna", "spedizione"]},
    {"id": "prezzi", "name": "Prezzi", "description": "", "keywords": ["prezzo", "costo"]},
]


def test_assign_themes_multilabel_and_unclassified():
    rows = [
        {"text": "consegna lenta e prezzo alto"},  # entrambi
        {"text": "prezzo ok"},                      # prezzi
        {"text": "nulla di rilevante"},             # nessuno
    ]
    by_theme, classified = assign_themes(rows, TAX)
    assert classified == 2
    assert len(by_theme["consegne"]) == 1
    assert len(by_theme["prezzi"]) == 2


def test_assign_word_boundary_no_substring_match():
    # "consegnare" NON deve matchare la keyword "consegna" (confine di parola)
    by_theme, classified = assign_themes([{"text": "vorrei consegnarexyz"}], TAX)
    assert classified == 0


def test_theme_breakdown_metrics_counts_and_delta():
    rows = [{"text": "consegna", "sentiment": -1.0, "reach": 10, "channel": "x",
             "published_at": "2026-05-04T00:00:00+00:00"} for _ in range(4)]
    prev = [{"text": "consegna", "sentiment": -1.0, "reach": 10, "channel": "x",
             "published_at": "2026-04-27T00:00:00+00:00"} for _ in range(2)]
    out = theme_breakdown(rows, prev, TAX, {})
    assert out["total"] == 4 and out["classified"] == 4 and out["unclassified"] == 0
    t = next(x for x in out["themes"] if x["id"] == "consegne")
    assert t["volume"] == 4
    assert t["sentiment"]["neg"] == 4
    assert t["sentiment_score"] == -1.0
    assert t["top_channel"] == "x"
    assert t["delta_volume_pct"] == 100  # 2 -> 4
    assert t["trend"] == [{"week_start": "2026-05-04", "volume": 4}]


def test_theme_breakdown_delta_none_without_previous():
    rows = [{"text": "consegna", "sentiment": 0.0, "published_at": "2026-05-04T00:00:00+00:00"}]
    out = theme_breakdown(rows, None, TAX, {})
    assert out["themes"][0]["delta_volume_pct"] is None

from sqlalchemy.orm import sessionmaker

from app.models import Project, ProjectThemes


def test_project_themes_roundtrip(db_engine, db_org_id):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P", org_id=db_org_id); s.add(p); s.flush()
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


def test_weak_signal_emerging_is_polarity_neutral_positive():
    tax = [
        {"id": "big", "name": "Big", "keywords": ["bigkw"]},
        {"id": "small", "name": "Small", "keywords": ["smallkw"]},
    ]
    rows = [{"text": "bigkw", "sentiment": 0.0, "published_at": "2026-05-04T00:00:00+00:00"} for _ in range(20)]
    rows += [{"text": "smallkw great", "sentiment": 1.0, "published_at": "2026-05-04T00:00:00+00:00"} for _ in range(3)]
    prev = [{"text": "bigkw", "sentiment": 0.0, "published_at": "2026-04-27T00:00:00+00:00"} for _ in range(20)]
    prev += [{"text": "smallkw", "sentiment": 1.0, "published_at": "2026-04-27T00:00:00+00:00"} for _ in range(1)]
    out = theme_breakdown(rows, prev, tax, {"weak_signal": {"max_share": 0.5, "growth_threshold": 50}})
    small = next(t for t in out["themes"] if t["id"] == "small")
    assert small["weak_signal"]["is"] is True
    assert "emerging" in small["weak_signal"]["reasons"]
    assert small["sentiment_score"] > 0  # positivo, eppure flaggato


def test_weak_signal_requires_low_volume():
    tax = [{"id": "a", "name": "A", "keywords": ["akw"]}]
    rows = [{"text": "akw", "sentiment": -1.0, "published_at": "2026-05-04T00:00:00+00:00"} for _ in range(10)]
    prev = [{"text": "akw", "sentiment": -1.0, "published_at": "2026-04-27T00:00:00+00:00"} for _ in range(1)]
    # tema unico => share 1.0 => non "debole" anche se molto negativo e in crescita
    out = theme_breakdown(rows, prev, tax, {"weak_signal": {"max_share": 0.05}})
    assert out["themes"][0]["weak_signal"]["is"] is False


def test_weak_signal_very_negative_marker():
    tax = [
        {"id": "big", "name": "Big", "keywords": ["bigkw"]},
        {"id": "small", "name": "Small", "keywords": ["smallkw"]},
    ]
    rows = [{"text": "bigkw", "sentiment": 0.0, "published_at": "2026-05-04T00:00:00+00:00"} for _ in range(20)]
    rows += [{"text": "smallkw", "sentiment": -1.0, "published_at": "2026-05-04T00:00:00+00:00"} for _ in range(2)]
    out = theme_breakdown(rows, None, tax, {"weak_signal": {"max_share": 0.5, "neg_threshold": -0.4}})
    small = next(t for t in out["themes"] if t["id"] == "small")
    assert small["weak_signal"]["is"] is True
    assert "very_negative" in small["weak_signal"]["reasons"]


def test_weak_signal_emerging_new_from_zero():
    # small is absent from prev_rows (prev_vol == 0) but present in current rows
    # => should be flagged emerging with delta_volume_pct None
    tax = [
        {"id": "big", "name": "Big", "keywords": ["bigkw"]},
        {"id": "small", "name": "Small", "keywords": ["smallkw"]},
    ]
    rows = [{"text": "bigkw", "sentiment": 0.0, "published_at": "2026-05-04T00:00:00+00:00"} for _ in range(20)]
    rows += [{"text": "smallkw", "sentiment": 0.0, "published_at": "2026-05-04T00:00:00+00:00"} for _ in range(2)]
    # prev has only big — small has prev_vol == 0
    prev = [{"text": "bigkw", "sentiment": 0.0, "published_at": "2026-04-27T00:00:00+00:00"} for _ in range(20)]
    out = theme_breakdown(rows, prev, tax, {"weak_signal": {"max_share": 0.5}})
    small = next(t for t in out["themes"] if t["id"] == "small")
    assert small["weak_signal"]["is"] is True
    assert "emerging" in small["weak_signal"]["reasons"]
    assert small["delta_volume_pct"] is None


def test_weak_signal_high_engagement():
    # Need >= 4 themes for _top_quartile to fire.
    # a, b, c each have ~20 mentions with low engagement (0.1)
    # d has ~2 mentions with high engagement (10.0) but share < max_share
    tax = [
        {"id": "a", "name": "A", "keywords": ["akw"]},
        {"id": "b", "name": "B", "keywords": ["bkw"]},
        {"id": "c", "name": "C", "keywords": ["ckw"]},
        {"id": "d", "name": "D", "keywords": ["dkw"]},
    ]
    rows = []
    for kw in ["akw", "bkw", "ckw"]:
        rows += [{"text": kw, "sentiment": 0.0, "engagement": 0.1,
                  "published_at": "2026-05-04T00:00:00+00:00"} for _ in range(20)]
    rows += [{"text": "dkw", "sentiment": 0.0, "engagement": 10.0,
              "published_at": "2026-05-04T00:00:00+00:00"} for _ in range(2)]
    # total classified = 62; d share = 2/62 ≈ 0.032 < max_share=0.1
    # engagement_avg for d = 10.0; for a/b/c ≈ 0.1 => d is top quartile
    out = theme_breakdown(rows, None, tax, {"weak_signal": {"max_share": 0.1}})
    d = next(t for t in out["themes"] if t["id"] == "d")
    assert d["share"] < 0.1
    assert d["engagement_avg"] == 10.0
    assert d["weak_signal"]["is"] is True
    assert "high_engagement" in d["weak_signal"]["reasons"]


def test_default_index_config_has_weak_signal():
    from app.metrics.indices import DEFAULT_INDEX_CONFIG
    ws = DEFAULT_INDEX_CONFIG["weak_signal"]
    assert ws["focus"] == "emergent"
    assert ws["max_share"] == 0.05

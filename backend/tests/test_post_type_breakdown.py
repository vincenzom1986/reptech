from sqlalchemy.orm import sessionmaker

from app.metrics.insights import post_type_breakdown
from app.models import Mention, Project


def test_post_type_column_roundtrip(db_engine, db_org_id):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P", org_id=db_org_id); s.add(p); s.flush()
        s.add(Mention(project_id=p.id, text="ciao", post_type="reply"))
        s.commit()
        row = s.query(Mention).filter_by(project_id=p.id).one()
        assert row.post_type == "reply"


def test_post_type_breakdown_counts_share_sentiment_and_order():
    rows = [
        {"post_type": "reply", "sentiment": -1.0},
        {"post_type": "reply", "sentiment": 0.0},
        {"post_type": "post", "sentiment": 1.0},
        {"post_type": None, "sentiment": None},  # → unknown
    ]
    out = post_type_breakdown(rows)
    assert [t["post_type"] for t in out] == ["post", "reply", "unknown"]  # ordine canonico, solo presenti
    reply = next(t for t in out if t["post_type"] == "reply")
    assert reply["volume"] == 2
    assert reply["share"] == 0.5
    assert reply["sentiment"] == {"pos": 0, "neu": 1, "neg": 1}
    unknown = next(t for t in out if t["post_type"] == "unknown")
    assert unknown["volume"] == 1


def test_post_type_breakdown_empty():
    assert post_type_breakdown([]) == []

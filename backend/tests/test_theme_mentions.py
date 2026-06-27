from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.metrics.themes import mentions_for_theme
from app.models import Mention, Project, ProjectThemes

THEME = {"id": "energia", "name": "Energia", "description": "", "keywords": ["eni", "gas"]}


def _rows(*texts):
    return [{"id": i, "text": t} for i, t in enumerate(texts)]


def test_mentions_for_theme_word_boundary():
    rows = _rows("che eni oggi", "ENI spa quota", "prezzo del gas", "venice beach", "elegant", "altro")
    got = mentions_for_theme(rows, THEME)
    texts = [r["text"] for r in got]
    assert texts == ["che eni oggi", "ENI spa quota", "prezzo del gas"]  # 'venice'/'elegant' esclusi (no confine), 'altro' niente


def test_mentions_for_theme_no_keywords_is_empty():
    assert mentions_for_theme(_rows("eni"), {"id": "x", "name": "X", "keywords": []}) == []


def test_mentions_for_theme_handles_none_text():
    rows = [{"id": 1, "text": None}, {"id": 2, "text": "eni"}]
    assert [r["id"] for r in mentions_for_theme(rows, THEME)] == [2]


def _seed(db_engine, db_org_id):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P", org_id=db_org_id); s.add(p); s.flush()
        s.add(ProjectThemes(project_id=p.id, themes=[
            {"id": "energia", "name": "Energia", "description": "", "keywords": ["eni"]},
        ]))
        rows = [
            Mention(project_id=p.id, channel="x", text="che eni oggi", sentiment=1.0,
                    published_at=datetime(2026, 5, 3, tzinfo=timezone.utc)),
            Mention(project_id=p.id, channel="x", text="ENI spa", sentiment=-1.0,
                    published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)),
            Mention(project_id=p.id, channel="x", text="venice beach", sentiment=0.0,  # sottostringa, NON match
                    published_at=datetime(2026, 5, 2, tzinfo=timezone.utc)),
            Mention(project_id=p.id, channel="y", text="eni in altro canale", sentiment=0.0,
                    published_at=datetime(2026, 5, 4, tzinfo=timezone.utc)),
        ]
        s.add_all(rows); s.commit()
        return p.id


def test_theme_mentions_endpoint(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    body = client.get(f"/projects/{pid}/themes/energia/mentions").json()
    assert body["theme_id"] == "energia" and body["theme_name"] == "Energia"
    assert body["total"] == 3  # i 3 'eni' veri; 'venice' escluso
    # ordinate per data desc: 05-04, 05-03, 05-01
    assert [m["text"] for m in body["mentions"]] == ["eni in altro canale", "che eni oggi", "ENI spa"]


def test_theme_mentions_respects_channel_filter(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    body = client.get(f"/projects/{pid}/themes/energia/mentions?channel=y").json()
    assert body["total"] == 1 and body["mentions"][0]["text"] == "eni in altro canale"


def test_theme_mentions_404_unknown_theme(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    assert client.get(f"/projects/{pid}/themes/nope/mentions").status_code == 404


def test_theme_mentions_404_no_taxonomy(client, db_engine, db_org_id):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="NT", org_id=db_org_id); s.add(p); s.commit(); pid = p.id
    assert client.get(f"/projects/{pid}/themes/x/mentions").status_code == 404


def test_theme_mentions_caps_at_50_but_total_is_full_count(client, db_engine, db_org_id):
    # 60 mention che matchano davvero 'eni' → total = 60 (intero), mentions limitate a 50 (cap)
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="CAP", org_id=db_org_id); s.add(p); s.flush()
        s.add(ProjectThemes(project_id=p.id, themes=[
            {"id": "energia", "name": "Energia", "description": "", "keywords": ["eni"]},
        ]))
        s.add_all([
            Mention(project_id=p.id, channel="x", text=f"eni post {i}", sentiment=0.0,
                    published_at=datetime(2026, 5, 1, tzinfo=timezone.utc))
            for i in range(60)
        ])
        s.commit()
        pid = p.id
    body = client.get(f"/projects/{pid}/themes/energia/mentions").json()
    assert body["total"] == 60
    assert len(body["mentions"]) == 50

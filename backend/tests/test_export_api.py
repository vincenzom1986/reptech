import io

from datetime import datetime, timezone

from openpyxl import load_workbook
from sqlalchemy.orm import sessionmaker

from app.models import Mention, Project


def _seed(db_engine, db_org_id):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P", org_id=db_org_id)
        s.add(p); s.flush()
        s.add(Mention(project_id=p.id, author_handle="@joe", text="love", channel="x",
                      sentiment=1.0, reach=100, published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def test_export_csv(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/export.csv")
    assert r.status_code == 200
    assert "text/csv" in r.headers["content-type"]
    assert "attachment" in r.headers["content-disposition"]
    assert "@joe" in r.text


def test_export_xlsx(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/export.xlsx")
    assert r.status_code == 200
    wb = load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == ["Mentions", "Summary"]


def test_export_pptx(client, db_engine, db_org_id):
    import io
    from pptx import Presentation
    pid = _seed(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/export.pptx")
    assert r.status_code == 200
    assert "presentationml.presentation" in r.headers["content-type"]
    assert "attachment" in r.headers["content-disposition"]
    prs = Presentation(io.BytesIO(r.content))
    assert len(prs.slides) >= 7  # deck completo senza insight/tassonomia

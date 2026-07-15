import io

from datetime import datetime, timezone

from openpyxl import load_workbook
from sqlalchemy.orm import sessionmaker

from app.models import IndexConfig, Mention, Project


def _seed_mixed(db_engine, db_org_id):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P", org_id=db_org_id); s.add(p); s.flush()
        s.add_all([
            Mention(project_id=p.id, author_handle="@clean", text="prodotto ok", channel="x",
                    published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)),
            Mention(project_id=p.id, author_handle="@spammer", text="promo promo", channel="x",
                    spam=True, published_at=datetime(2026, 5, 2, tzinfo=timezone.utc)),
        ])
        s.commit(); return p.id


def test_export_csv_excludes_spam_by_default(client, db_engine, db_org_id):
    pid = _seed_mixed(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/export.csv")
    assert "@clean" in r.text and "@spammer" not in r.text


def test_export_csv_honors_exclude_spam_false(client, db_engine, db_org_id):
    pid = _seed_mixed(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/export.csv?exclude_spam=false")
    assert "@clean" in r.text and "@spammer" in r.text  # toggle OFF → include spam


def _seed_brand(db_engine, db_org_id):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P", org_id=db_org_id); s.add(p); s.flush()
        s.add(IndexConfig(project_id=p.id,
                          config={"tracked_brands": [{"name": "Acme", "keywords": ["acme"]}]}))
        s.add_all([
            Mention(project_id=p.id, author_handle="@fan", text="amo acme davvero", channel="x",
                    published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)),
            Mention(project_id=p.id, author_handle="@altro", text="parlo di altro", channel="x",
                    published_at=datetime(2026, 5, 2, tzinfo=timezone.utc)),
        ])
        s.commit(); return p.id


def test_export_csv_honors_brand_filter(client, db_engine, db_org_id):
    pid = _seed_brand(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/export.csv?brand=Acme")
    assert "@fan" in r.text and "@altro" not in r.text


def test_export_csv_unknown_brand_422(client, db_engine, db_org_id):
    pid = _seed_brand(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/export.csv?brand=NonEsiste")
    assert r.status_code == 422


def _seed(db_engine, db_org_id):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P", org_id=db_org_id)
        s.add(p); s.flush()
        s.add(Mention(project_id=p.id, author_handle="@joe", text="love", channel="x",
                      sentiment=1.0, reach=100, published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def test_iter_rows_matches_fetch_rows(db_engine, db_org_id):
    """_fetch_rows e' derivata da _iter_rows → non possono divergere."""
    from app.api.analytics import _fetch_rows, _iter_rows
    pid = _seed(db_engine, db_org_id)
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        bulk = _fetch_rows(s, pid, None, None, None)
        streamed = list(_iter_rows(s, pid, None, None, None))
    assert streamed == bulk
    assert len(bulk) > 0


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

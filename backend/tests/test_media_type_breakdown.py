from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.models import Project, Mention
from app.metrics.insights import normalize_media_type, media_type_breakdown
from app.metrics.sql_summary import sql_media_type_breakdown, _summary_where


def test_normalize_media_type_cases():
    assert normalize_media_type(None) == "(sconosciuto)"
    assert normalize_media_type("") == "(sconosciuto)"
    assert normalize_media_type("   ") == "(sconosciuto)"
    assert normalize_media_type("PHOTO") == "Foto"
    assert normalize_media_type("photo") == "Foto"          # case-insensitive
    assert normalize_media_type("PHOTO,PHOTO,PHOTO,PHOTO") == "Foto"  # ripetuti → singolo
    assert normalize_media_type("VIDEO") == "Video"
    assert normalize_media_type("CAROUSEL") == "Carosello"
    assert normalize_media_type("LINK") == "Link"
    assert normalize_media_type("GIF") == "GIF"
    assert normalize_media_type("PHOTO,LINK") == "Misto"     # tipi diversi → Misto
    assert normalize_media_type("VIDEO,PHOTO") == "Misto"
    assert normalize_media_type(" \tnews\t ") == "News"      # token sconosciuto → Title
    assert normalize_media_type("post") == "Post"


def test_media_type_breakdown_counts_posts_per_category():
    rows = [
        {"media_type": "PHOTO,PHOTO,PHOTO"},   # Foto
        {"media_type": "PHOTO"},               # Foto
        {"media_type": "VIDEO"},               # Video
        {"media_type": "PHOTO,LINK"},          # Misto
        {"media_type": None},                  # (sconosciuto)
    ]
    out = media_type_breakdown(rows)
    as_dict = {d["media_type"]: d["volume"] for d in out}
    assert as_dict == {"Foto": 2, "Video": 1, "Misto": 1, "(sconosciuto)": 1}
    # ordinamento: volume desc, poi label asc
    assert out[0]["media_type"] == "Foto" and out[0]["volume"] == 2


def test_pure_sql_parity_with_combos(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="MT", org_id=db_org_id); s.add(p); s.flush()
        combos = ["PHOTO,PHOTO,PHOTO,PHOTO", "PHOTO", "VIDEO", "PHOTO,LINK",
                  "VIDEO,LINK", None, "CAROUSEL", "photo"]
        for i, mt in enumerate(combos):
            s.add(Mention(project_id=p.id, author_handle=f"a{i}", media_type=mt,
                          reach=1, sentiment=0.0,
                          published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)))
        s.commit()
        pid = p.id
    with S() as s:
        conds = _summary_where(pid, None, None, None)
        sql_out = sql_media_type_breakdown(s, conds)
        # pure oracle sulle stesse righe
        rows = [{"media_type": mt} for mt in combos]
        pure_out = media_type_breakdown(rows)
        assert sql_out == pure_out  # byte-identico
        assert {d["media_type"] for d in sql_out} == {"Foto", "Video", "Misto", "(sconosciuto)", "Carosello"}

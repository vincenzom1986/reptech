"""Themes made explainable: keywords, share of total, overlap between themes, a page summary,
lazy examples (noise-free with fallback) and a persisted build note. Existing fields must not move."""
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.api import themes as themes_api
from app.metrics.theme_store import load_theme_assignments
from app.metrics.themes import theme_breakdown, theme_network
from app.models import Mention, Project, ProjectThemes

TAX = [
    {"id": "gioco", "name": "Gioco", "description": "d", "keywords": ["slot", "bonus"]},
    {"id": "fiere", "name": "Fiere", "description": "d", "keywords": ["fiera", "expo"]},
    {"id": "vuoto", "name": "Vuoto", "description": "d", "keywords": ["zzzz"]},
]

ROWS = [
    {"id": 1, "text": "slot e bonus", "sentiment": 0.5, "reach": 1, "engagement": 0, "channel": "a", "published_at": "2026-05-01T10:00:00", "author_handle": "u1", "text_sig": "1"},
    {"id": 2, "text": "slot alla fiera", "sentiment": 0.0, "reach": 1, "engagement": 0, "channel": "a", "published_at": "2026-05-02T10:00:00", "author_handle": "u2", "text_sig": "2"},
    {"id": 3, "text": "fiera expo", "sentiment": -0.5, "reach": 1, "engagement": 0, "channel": "b", "published_at": "2026-05-03T10:00:00", "author_handle": "u3", "text_sig": "3"},
    {"id": 4, "text": "niente di rilevante", "sentiment": 0.0, "reach": 1, "engagement": 0, "channel": "b", "published_at": "2026-05-04T10:00:00", "author_handle": "u4", "text_sig": "4"},
    {"id": 5, "text": "bonus slot fiera", "sentiment": 0.0, "reach": 1, "engagement": 0, "channel": "b", "published_at": "2026-05-05T10:00:00", "author_handle": "u5", "text_sig": "5"},
]


def _plain(result):
    new = {"keywords", "share_of_total", "overlap"}
    return {**result, "themes": [{k: v for k, v in t.items() if k not in new} for t in result["themes"]]}


def test_explain_adds_fields_without_changing_existing_ones():
    base = theme_breakdown(ROWS, None, TAX, {})
    rich = theme_breakdown(ROWS, None, TAX, {}, explain=True)
    rich_wo_new = _plain({k: v for k, v in rich.items() if k != "summary"})
    assert rich_wo_new == base
    assert "summary" not in base and "overlap" not in base["themes"][0]


def test_keywords_and_share_of_total():
    rich = theme_breakdown(ROWS, None, TAX, {}, explain=True)
    by_id = {t["id"]: t for t in rich["themes"]}
    assert by_id["gioco"]["keywords"] == ["slot", "bonus"]
    assert by_id["gioco"]["volume"] == 3
    assert by_id["gioco"]["share_of_total"] == 0.6      # 3 of 5 mentions, not of the 4 classified
    assert by_id["vuoto"]["share_of_total"] == 0.0


def test_overlap_per_theme_and_summary_match_theme_network():
    rich = theme_breakdown(ROWS, None, TAX, {}, explain=True)
    by_id = {t["id"]: t for t in rich["themes"]}
    g = by_id["gioco"]["overlap"]
    assert g["multi"] == 2 and g["multi_pct"] == round(2 / 3 * 100, 1)
    assert [w["id"] for w in g["with"]] == ["fiere"] and g["with"][0]["count"] == 2
    assert by_id["fiere"]["overlap"]["multi"] == 2
    assert by_id["vuoto"]["overlap"] == {"multi": 0, "multi_pct": 0.0, "with": []}
    net = theme_network(ROWS, TAX, {t["id"]: t["name"] for t in TAX})["stats"]
    s = rich["summary"]
    assert s["multi_theme"] == net["multi_theme"] == 2
    assert s["multi_pct"] == net["cross_theme_pct"]
    assert s["classified"] == 4 and s["unclassified"] == 1 and s["total"] == 5
    assert s["covered_pct"] == 80.0 and s["unclassified_pct"] == 20.0
    assert s["themes_with_posts"] == 2


def test_overlap_same_in_store_and_live_path():
    store = {1: ["gioco"], 2: ["gioco", "fiere"], 3: ["fiere"], 5: ["gioco", "fiere"]}
    live = theme_breakdown(ROWS, None, TAX, {}, explain=True)
    fast = theme_breakdown(ROWS, None, TAX, {}, assignments=store, explain=True)
    assert [t["overlap"] for t in live["themes"]] == [t["overlap"] for t in fast["themes"]]
    assert live["summary"] == fast["summary"]


# ---- lazy examples -------------------------------------------------------------------------

def _seed(db_engine, org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="P", org_id=org_id)
        s.add(p)
        s.flush()
        s.add(ProjectThemes(project_id=p.id, themes=TAX[:2]))
        d = datetime(2026, 5, 1, 12, tzinfo=timezone.utc)

        def m(text, likes, author, **kw):
            return Mention(project_id=p.id, text=text, likes=likes, comments=0, shares=0,
                           author_handle=author, published_at=d, url=f"https://x/{author}", **kw)
        s.add_all([
            m("slot noiosa", 900, "admin"),                      # placeholder author: noise
            m("slot buona uno", 50, "mario"),
            m("slot buona due", 40, "lucia"),
            m("slot buona tre", 30, "paolo"),
            m("slot buona quattro", 20, "anna"),
            m("fiera sola", 5, "admin"),                         # only noisy post of its theme
            m("fiera spam", 3, "admin2"),
        ])
        s.commit()
        return p.id


def test_examples_prefer_clean_posts_and_fall_back_when_only_noise(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    S = sessionmaker(bind=db_engine)
    with S() as db:
        load_theme_assignments(db, pid)
        out = themes_api._theme_examples_payload(db, pid, None, None, None, True, True, None)
    ex = out["examples"]
    assert [e["author_handle"] for e in ex["gioco"]] == ["mario", "lucia", "paolo"]   # admin (900 likes) skipped
    assert all(e["interactions"] is not None and "text" in e and "url" in e for e in ex["gioco"])
    assert [e["author_handle"] for e in ex["fiere"]] == ["admin", "admin2"]           # fallback: noise is all there is


def test_examples_truncate_text_to_160_chars(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="P2", org_id=db_org_id)
        s.add(p); s.flush()
        s.add(ProjectThemes(project_id=p.id, themes=TAX[:1]))
        s.add(Mention(project_id=p.id, text="slot " + "x" * 400, likes=1, author_handle="mario"))
        s.commit(); pid = p.id
    with S() as db:
        out = themes_api._theme_examples_payload(db, pid, None, None, None, True, True, None)
    t = out["examples"]["gioco"][0]["text"]
    assert len(t) <= 161 and t.endswith("…")


def test_examples_endpoint_is_lazy_cached_and_scoped(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/themes/examples")
    assert r.status_code == 200
    assert set(r.json()["examples"]) == {"gioco", "fiere"}
    assert client.get(f"/projects/{pid}/themes/examples?brand=Inesistente").status_code == 422
    assert client.get("/projects/999999/themes/examples").status_code == 404


def test_examples_without_taxonomy_is_empty(client, db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="P3", org_id=db_org_id); s.add(p); s.commit(); pid = p.id
    assert client.get(f"/projects/{pid}/themes/examples").json() == {"examples": {}}


# ---- build note ---------------------------------------------------------------------------

def test_generic_keywords_dropped_is_persisted_and_served(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        row = s.query(ProjectThemes).filter(ProjectThemes.project_id == pid).one()
        row.sample_size = 400
        row.meta = {"generic_keywords_dropped": [{"theme": "gioco", "keyword": "bonus", "reason": "generic"}]}
        s.commit()
    meta = client.get(f"/projects/{pid}/themes").json()["meta"]
    assert meta["sample_size"] == 400
    assert meta["generic_keywords_dropped"][0]["keyword"] == "bonus"
    s2 = client.get(f"/projects/{pid}/themes").json()["summary"]
    assert s2["total"] == 7


def test_meta_defaults_to_empty_list_for_old_taxonomies(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    assert client.get(f"/projects/{pid}/themes").json()["meta"]["generic_keywords_dropped"] == []

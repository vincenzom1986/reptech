from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.main import app
from app.models import Project, Mention, ProjectThemes
from app.metrics.themes import theme_network

_TAX = [
    {"id": "prezzi", "name": "Prezzi", "keywords": ["prezzo", "caro"]},
    {"id": "gusto", "name": "Gusto", "keywords": ["buono", "gustoso"]},
    {"id": "salute", "name": "Salute", "keywords": ["salute", "omega"]},
]


def test_theme_network_cooccurrence_and_stats():
    rows = [
        {"text": "prezzo troppo caro ma buono", "sentiment": 0.5, "reach": 10},   # prezzi+gusto
        {"text": "che prezzo assurdo", "sentiment": -0.8, "reach": 5},            # prezzi
        {"text": "buono e fa bene alla salute omega", "sentiment": 0.9, "reach": 20},  # gusto+salute
        {"text": "niente tema qui", "sentiment": 0.0, "reach": 1},                # nessuno
    ]
    net = theme_network(rows, _TAX, {t["id"]: t["name"] for t in _TAX})
    nodes = {n["id"]: n for n in net["nodes"]}
    assert set(nodes) == {"prezzi", "gusto", "salute"}
    assert nodes["prezzi"]["volume"] == 2 and nodes["prezzi"]["name"] == "Prezzi"
    assert nodes["gusto"]["volume"] == 2 and nodes["gusto"]["reach"] == 30  # 10 + 20
    # archi: prezzi-gusto (1), gusto-salute (1)
    edge = {(e["source"], e["target"]): e["weight"] for e in net["edges"]}
    assert edge.get(("gusto", "prezzi")) == 1 and edge.get(("gusto", "salute")) == 1
    st = net["stats"]
    assert st["classified"] == 3        # 3 mention matchano ≥1 tema (la 4a no)
    assert st["multi_theme"] == 2       # 2 mention matchano ≥2 temi
    assert st["cross_theme_pct"] == round(2 / 3 * 100, 1)
    assert st["isolated"] == []         # tutti connessi


def test_theme_network_isolated_and_min_weight():
    rows = [
        {"text": "prezzo caro", "sentiment": None, "reach": 0},   # prezzi (solo)
        {"text": "prezzo caro", "sentiment": None, "reach": 0},   # prezzi (solo)
        {"text": "buono salute omega", "sentiment": 0.2, "reach": 0},  # gusto+salute
    ]
    net = theme_network(rows, _TAX, {t["id"]: t["name"] for t in _TAX})
    assert net["nodes"]  # prezzi, gusto, salute presenti
    assert "prezzi" in net["stats"]["isolated"]  # prezzi non co-occorre con altri
    assert {(e["source"], e["target"]) for e in net["edges"]} == {("gusto", "salute")}
    assert next(n for n in net["nodes"] if n["id"] == "prezzi")["sentiment_score"] is None
    # min_weight=2 elimina l'arco di peso 1
    net2 = theme_network(rows, _TAX, {t["id"]: t["name"] for t in _TAX}, min_weight=2)
    assert net2["edges"] == []


def _seed(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="TN", org_id=db_org_id); s.add(p); s.flush()
        s.add(ProjectThemes(project_id=p.id, themes=_TAX, model="fake", sample_size=0))
        for i, txt in enumerate(["prezzo caro ma buono", "che prezzo", "buono salute omega"]):
            s.add(Mention(project_id=p.id, text=txt, channel="x", sentiment=0.0,
                          published_at=datetime(2026, 5, 1, 12, i, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def test_theme_network_endpoint(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/theme-network")
    assert r.status_code == 200
    body = r.json()
    assert body["needs_generation"] is False
    assert {n["id"] for n in body["nodes"]} == {"prezzi", "gusto", "salute"}
    assert "stats" in body and "cross_theme_pct" in body["stats"]


def test_theme_network_endpoint_no_taxonomy(client, db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="NoTax", org_id=db_org_id); s.add(p); s.flush()
        pid = p.id; s.commit()
    r = client.get(f"/projects/{pid}/analytics/theme-network")
    assert r.status_code == 200 and r.json()["needs_generation"] is True
    assert r.json()["nodes"] == []


def test_theme_network_node_media_and_post_types():
    rows = [
        {"text": "prezzo caro", "sentiment": 0.0, "reach": 0, "media_type": "PHOTO", "post_type": "post"},
        {"text": "prezzo caro", "sentiment": 0.0, "reach": 0, "media_type": "VIDEO,LINK", "post_type": "repost"},
        {"text": "prezzo caro", "sentiment": 0.0, "reach": 0, "media_type": "PHOTO", "post_type": "post"},
    ]
    net = theme_network(rows, _TAX, {t["id"]: t["name"] for t in _TAX})
    prezzi = next(n for n in net["nodes"] if n["id"] == "prezzi")
    assert {m["label"]: m["count"] for m in prezzi["media"]} == {"Foto": 2, "Misto": 1}
    assert prezzi["media"][0]["label"] == "Foto"  # ordinato per count desc
    assert {p["type"]: p["count"] for p in prezzi["post_types"]} == {"post": 2, "repost": 1}
    assert prezzi["post_types"][0]["type"] == "post"


def test_theme_network_media_post_types_defaults():
    rows = [{"text": "prezzo caro", "sentiment": 0.0, "reach": 0, "media_type": None, "post_type": ""}]
    net = theme_network(rows, _TAX, {t["id"]: t["name"] for t in _TAX})
    prezzi = next(n for n in net["nodes"] if n["id"] == "prezzi")
    assert prezzi["media"] == [{"label": "(sconosciuto)", "count": 1}]
    assert prezzi["post_types"] == [{"type": "unknown", "count": 1}]


def test_theme_network_subnodes_and_subedges():
    rows = [
        {"text": "prezzo troppo caro", "sentiment": 0.0, "reach": 0},   # prezzi: 'prezzo' + 'caro'
        {"text": "che prezzo assurdo", "sentiment": 0.0, "reach": 0},   # prezzi: solo 'prezzo'
        {"text": "buono e gustoso", "sentiment": 0.0, "reach": 0},      # gusto: 'buono' + 'gustoso'
    ]
    net = theme_network(rows, _TAX, {t["id"]: t["name"] for t in _TAX})
    subs = {s["id"]: s["volume"] for s in net["subnodes"]}
    assert subs.get("prezzi::prezzo") == 2   # 2 mention citano 'prezzo'
    assert subs.get("prezzi::caro") == 1      # 1 cita 'caro'
    assert subs.get("gusto::buono") == 1 and subs.get("gusto::gustoso") == 1
    # keyword di 'salute' non citate → nessun sotto-nodo salute
    assert not any(s["theme_id"] == "salute" for s in net["subnodes"])
    # subedges padre-figlio coerenti coi subnodes
    assert {"source": "prezzi", "target": "prezzi::prezzo"} in net["subedges"]
    ids = {s["id"] for s in net["subnodes"]}
    assert all(e["target"] in ids and e["source"] == e["target"].split("::")[0] for e in net["subedges"])

"""Sentiment gratuito a regole (F4) e «maestro e allievo» (F5)."""
import math
import random
from datetime import datetime, timezone

import pytest
from sqlalchemy import func
from sqlalchemy.orm import sessionmaker

from app.api import sentiment as sentiment_api
from app.metrics import sentiment_student
from app.metrics.sentiment_rules import score_text
from app.models.mention import Mention
from app.models.project import Project

POS_WORDS = ["ottimo", "splendido", "bravissimi", "contenti", "fantastico", "consigliato"]
NEG_WORDS = ["pessimo", "scadente", "truffa", "vergogna", "delusi", "disastro"]
NEU_WORDS = ["oggi", "domani", "negozio", "orario", "apertura", "milano"]


# ------------------------------------------------------------------ regole (pure)

def test_rules_polarity_and_threshold():
    assert score_text("Servizio ottimo, grazie!") > 0.33
    assert score_text("Che schifo, vergogna") < -0.33
    assert score_text("Oggi piove a Milano") == 0.0
    assert score_text("") == 0.0 and score_text(None) == 0.0


def test_rules_negation_flips_and_boost_raises():
    assert score_text("non è buono") < -0.33
    assert score_text("non è per niente brutto") > 0
    assert score_text("molto bello") > score_text("bello")


def test_rules_emoji_and_hashtag():
    assert score_text("😍😍") > 0.33
    assert score_text("😡") < -0.33
    assert score_text("#vergogna") < -0.33


def test_rules_score_stays_within_range():
    assert -1 <= score_text("schifo " * 50 + "😡" * 9) < -0.9


# ------------------------------------------------------------------ allievo (puro)

def _make(n, rnd, independent=False):
    pools = {"pos": POS_WORDS, "neg": NEG_WORDS, "neu": NEU_WORDS}
    out = []
    for i in range(n):
        cls = ("pos", "neg", "neu")[i % 3]
        words = rnd.sample(pools[cls] if not independent else NEU_WORDS, 3)
        label = {"pos": 0.8, "neg": -0.8, "neu": 0.0}[cls if not independent else rnd.choice(("pos", "neg", "neu"))]
        out.append((" ".join(words) + f" parola{i % 4}", label))
    return out


def test_student_learns_separable_data():
    model, val = sentiment_student.train_and_validate(_make(120, random.Random(1)))
    assert val.ok and val.accuracy > 0.9 and val.n_holdout >= 10
    assert model.score("ottimo fantastico consigliato") > 0.33
    assert model.score("pessimo truffa disastro") < -0.33
    assert -1 <= model.score("qualunque cosa mai vista") <= 1


def test_student_refuses_when_labels_are_not_learnable():
    model, val = sentiment_student.train_and_validate(_make(150, random.Random(2), independent=True))
    assert model is None and not val.ok and val.reason == "non_migliora"


def test_student_refuses_with_too_few_examples():
    model, val = sentiment_student.train_and_validate(_make(10, random.Random(3)))
    assert model is None and val.reason == "pochi_esempi"


# ------------------------------------------------------------------ API

def _inline(monkeypatch, db_engine):
    monkeypatch.setattr(sentiment_api, "_spawn", lambda target: target())
    monkeypatch.setattr(sentiment_api, "_SESSION_FACTORY", sessionmaker(bind=db_engine))


def _seed(db_engine, org_id, n=0):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="RulesP", org_id=org_id)
        s.add(p); s.flush()
        base = dict(project_id=p.id, channel="tiktok", published_at=datetime(2026, 7, 1, tzinfo=timezone.utc))
        s.add(Mention(**base, text="servizio ottimo grazie"))
        s.add(Mention(**base, text="che vergogna"))
        s.add(Mention(**base, text="già valutata", sentiment=0.9))
        s.add(Mention(**base, text="spam ottimo", spam=True))
        s.add(Mention(**base, text=None))
        for i in range(n):
            cls = i % 3
            words = random.Random(i).sample((POS_WORDS, NEG_WORDS, NEU_WORDS)[cls], 3)
            s.add(Mention(**base, text=" ".join(words) + f" parola{i % 4} n{i}"))
        s.commit()
        return p.id


def test_rules_job_free_and_only_missing(client, db_engine, db_org_id, monkeypatch, ai_off, recorder=None):
    pid = _seed(db_engine, db_org_id)
    _inline(monkeypatch, db_engine)
    r = client.post(f"/projects/{pid}/sentiment/rules")          # AI spenta: deve funzionare lo stesso
    assert r.status_code == 202 and r.json()["total"] == 2
    st = client.get(f"/projects/{pid}/sentiment/enrich/status").json()
    assert st["status"] == "done" and st["done"] == 2 and st["rules_count"] == 2 and st["remaining"] == 0
    S = sessionmaker(bind=db_engine)
    with S() as s:
        rows = {m.text: (m.sentiment, m.sentiment_source) for m in s.query(Mention).filter(Mention.project_id == pid)}
        assert s.query(func.count()).select_from(Mention).filter(Mention.sentiment_source == "rules").scalar() == 2
    assert rows["servizio ottimo grazie"][0] > 0.33 and rows["servizio ottimo grazie"][1] == "rules"
    assert rows["che vergogna"][0] < -0.33
    assert rows["già valutata"] == (0.9, None)                    # il voto del file non si tocca
    assert rows["spam ottimo"] == (None, None)


def test_rules_double_start_409(client, db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id)
    monkeypatch.setattr(sentiment_api, "_SESSION_FACTORY", sessionmaker(bind=db_engine))
    monkeypatch.setattr(sentiment_api, "_spawn", lambda target: None)
    assert client.post(f"/projects/{pid}/sentiment/rules").status_code == 202
    assert client.post(f"/projects/{pid}/sentiment/rules").status_code == 409


class _Teacher:
    """Maestro finto: vota dalle parole del testo (come farebbe un'AI) e conta le chiamate."""
    def __init__(self, constant=None):
        self.calls, self.constant = 0, constant

    def score(self, texts, *, model=None, db=None, org_id=None):
        self.calls += 1
        if self.constant is not None:
            return [self.constant] * len(texts)
        return [0.8 if any(w in t for w in POS_WORDS) else -0.8 if any(w in t for w in NEG_WORDS) else 0.0
                for t in texts]


def _with_teacher(teacher):
    from app.ai.sentiment import get_sentiment_scorer
    from app.main import app
    app.dependency_overrides[get_sentiment_scorer] = lambda: teacher
    return app, get_sentiment_scorer


@pytest.fixture(autouse=True)
def _key(org_key):
    org_key("anthropic")


def test_student_end_to_end(client, db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id, n=300)
    _inline(monkeypatch, db_engine)
    client.post(f"/projects/{pid}/sentiment/rules")               # prima il voto di base gratuito
    teacher = _Teacher()
    app, dep = _with_teacher(teacher)
    try:
        r = client.post(f"/projects/{pid}/sentiment/student")
        assert r.status_code == 202
        st = client.get(f"/projects/{pid}/sentiment/enrich/status").json()
    finally:
        app.dependency_overrides.pop(dep, None)
    assert st["status"] == "done" and st["report"]["ok"] is True and st["report"]["accuracy"] > 0.9
    sampled = math.ceil(len(range(0, 302, max(1, 302 // 400))) / 20)
    assert teacher.calls == sampled                                # il maestro vota solo il campione
    S = sessionmaker(bind=db_engine)
    with S() as s:
        by_src = dict(s.query(Mention.sentiment_source, func.count(Mention.id))
                      .filter(Mention.project_id == pid).group_by(Mention.sentiment_source).all())
        gia = s.query(Mention).filter(Mention.project_id == pid, Mention.text == "già valutata").one()
    assert by_src.get("llm", 0) > 0 and by_src.get("student", 0) + by_src.get("llm", 0) == 302
    assert "rules" not in by_src                                   # il voto di base e' stato migliorato
    assert gia.sentiment == 0.9 and gia.sentiment_source is None   # il voto del file non si tocca


def test_student_not_applied_when_it_does_not_beat_baseline(client, db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id, n=300)
    _inline(monkeypatch, db_engine)
    app, dep = _with_teacher(_Teacher(constant=0.0))               # maestro che dice sempre «neutro»
    try:
        client.post(f"/projects/{pid}/sentiment/student")
        st = client.get(f"/projects/{pid}/sentiment/enrich/status").json()
    finally:
        app.dependency_overrides.pop(dep, None)
    assert st["status"] == "done" and st["report"]["ok"] is False and st["report"]["reason"] == "non_migliora"
    S = sessionmaker(bind=db_engine)
    with S() as s:
        assert s.query(func.count(Mention.id)).filter(Mention.sentiment_source == "student").scalar() == 0


def test_student_needs_ai_on(client, db_engine, db_org_id, ai_off):
    pid = _seed(db_engine, db_org_id, n=100)
    assert client.post(f"/projects/{pid}/sentiment/student").status_code == 409


def test_student_too_few_texts_422(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id, n=0)
    assert client.post(f"/projects/{pid}/sentiment/student").status_code == 422


def test_student_estimate_is_exact_and_free_of_llm(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id, n=300)
    r = client.post(f"/projects/{pid}/ai/estimate", json={"feature": "sentiment_student", "model": None, "params": {}})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["calls"] == math.ceil(302 / 20) and body["approx"] is False


# ------------------------------------------------------------------ regressioni dalla revisione

def test_sample_is_spread_over_the_whole_project(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id, n=300)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        ids = sorted(r[0] for r in s.query(Mention.id).filter(Mention.project_id == pid, Mention.text.isnot(None),
                                                               Mention.spam.isnot(True)).all())
        picked = [i for i, _ in sentiment_api.student_sample(s, pid, n=100)]
    assert len(picked) == 100 and picked[0] == ids[0]
    assert picked[-1] > ids[len(ids) * 3 // 4]            # arriva fino in fondo, non solo ai primi


def test_ai_sentiment_job_also_redoes_rules_rows(client, db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id)
    _inline(monkeypatch, db_engine)
    client.post(f"/projects/{pid}/sentiment/rules")
    app, dep = _with_teacher(_Teacher(constant=0.5))
    try:
        r = client.post(f"/projects/{pid}/sentiment/enrich")
    finally:
        app.dependency_overrides.pop(dep, None)
    assert r.status_code == 202 and r.json()["total"] == 2        # le 2 righe col voto di base
    S = sessionmaker(bind=db_engine)
    with S() as s:
        assert s.query(func.count(Mention.id)).filter(Mention.project_id == pid,
                                                      Mention.sentiment_source == "llm").scalar() == 2


def test_retry_reuses_paid_ai_votes(client, db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id, n=700)
    _inline(monkeypatch, db_engine)
    app, dep = _with_teacher(_Teacher(constant=0.0))
    try:
        client.post(f"/projects/{pid}/sentiment/student")          # 1° giro: non migliora, voti AI salvati
        first = client.get(f"/projects/{pid}/sentiment/enrich/status").json()["report"]["taught"]
        client.post(f"/projects/{pid}/sentiment/student")
        second = client.get(f"/projects/{pid}/sentiment/enrich/status").json()["report"]["taught"]
    finally:
        app.dependency_overrides.pop(dep, None)
    assert second > first                                           # il 2° giro parte anche dai voti già pagati


def test_student_without_known_words_stays_neutral():
    model, val = sentiment_student.train_and_validate(_make(120, random.Random(5)))
    assert model.score("zzz qqq") == 0.0


def test_student_teacher_progress_counts_the_sample(client, db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id, n=300)
    _inline(monkeypatch, db_engine)
    seen = {}

    class Spy(_Teacher):
        def score(self, texts, **kw):
            seen["total"] = sentiment_api._JOBS[pid]["total"]
            return super().score(texts, **kw)

    app, dep = _with_teacher(Spy())
    try:
        client.post(f"/projects/{pid}/sentiment/student")
    finally:
        app.dependency_overrides.pop(dep, None)
    assert seen["total"] == 302                                     # durante il maestro: totale = campione

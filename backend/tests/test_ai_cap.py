"""AI opzionale F2 (Task 9): tetto mensile morbido per organizzazione.

Nessuna chiamata reale: litellm è un modulo finto o i generatori sono Fake."""
import sys
import types
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy.orm import sessionmaker

from app.ai.errors import AiCapReachedError
from app.models import (AiModelPrice, AiUsage, AuditEvent, Mention, OrgAiSettings, Project, User,
                        Session as DbSession)
from app.security.passwords import hash_password
from app.security.tokens import new_token

MODEL = "anthropic/claude-sonnet-4-6"
_MSGS = [{"role": "user", "content": "ciao"}]


def _fake_litellm(monkeypatch, calls=None, exc=None):
    mod = types.ModuleType("litellm")

    def completion(**kw):
        if calls is not None:
            calls.append(kw)
        if exc is not None:
            raise exc
        return types.SimpleNamespace(
            choices=[types.SimpleNamespace(message=types.SimpleNamespace(content="ok"))],
            usage=types.SimpleNamespace(prompt_tokens=10, completion_tokens=5))

    mod.completion = completion
    monkeypatch.setitem(sys.modules, "litellm", mod)


def _settings(db, org_id, *, cap=None, mode="warn", enabled=True):
    row = db.get(OrgAiSettings, org_id)
    if row is None:
        row = OrgAiSettings(org_id=org_id)
        db.add(row)
    row.ai_enabled, row.monthly_cap_eur, row.cap_mode = enabled, cap, mode
    db.commit()


def _usage(db, org_id, cost, *, status="ok", created_at=None):
    db.add(AiUsage(org_id=org_id, feature="insight", model=MODEL, tokens_in=1, tokens_out=1,
                   cost_eur=cost, status=status,
                   created_at=created_at or datetime.now(timezone.utc).replace(tzinfo=None)))
    db.commit()


def _complete(db, org_id, **kw):
    from app.ingest.ai.llm import complete
    return complete(_MSGS, model=MODEL, db=db, org_id=org_id, **kw)


@pytest.fixture
def keyed(org_key, monkeypatch):
    for k in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "OPENROUTER_API_KEY", "GEMINI_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    org_key("anthropic")


def _login(raw_client, auth_org):
    raw_client.cookies.set("ri_session", auth_org["cookie"])
    return raw_client


def _admin_cookie(db_engine, org_id):
    with sessionmaker(bind=db_engine)() as s:
        u = User(org_id=org_id, email="adm@t.io", password_hash=hash_password("x"), name="A",
                 role="admin", email_verified=True)
        s.add(u); s.flush()
        plain, h = new_token()
        s.add(DbSession(user_id=u.id, token_hash=h, expires_at=datetime.now(timezone.utc) + timedelta(days=1)))
        s.commit()
    return plain


def _add_key(db_engine, org_id):
    from app.models import ProviderKey
    from app.security.crypto import encrypt
    with sessionmaker(bind=db_engine)() as s:
        s.add(ProviderKey(org_id=org_id, provider="anthropic", encrypted_key=encrypt("k")))
        s.commit()


# ---- policy ----

def test_no_cap_by_default(db, db_org_id, keyed, monkeypatch):
    from app.ai.policy import spent_month_eur
    calls = []
    _fake_litellm(monkeypatch, calls)
    _settings(db, db_org_id)                       # nessun tetto
    _usage(db, db_org_id, 9999.0)
    assert _complete(db, db_org_id) == "ok" and len(calls) == 1
    assert spent_month_eur(db, db_org_id) == 9999.0


def test_warn_mode_allows_and_flags(client, db, db_org_id, keyed, monkeypatch):
    calls = []
    _fake_litellm(monkeypatch, calls)
    _settings(db, db_org_id, cap=Decimal("5.00"), mode="warn")
    _usage(db, db_org_id, 7.5)
    assert _complete(db, db_org_id) == "ok" and len(calls) == 1      # non blocca
    st = client.get("/ai/status").json()
    assert st["cap_exceeded"] is True and st["cap_eur"] == 5.0 and st["cap_mode"] == "warn"
    assert st["spent_month_eur"] == 7.5


def test_block_mode_raises_409_cap_reached(client, db, db_org_id, keyed, monkeypatch):
    calls = []
    _fake_litellm(monkeypatch, calls)
    _settings(db, db_org_id, cap=Decimal("5.00"), mode="block")
    _usage(db, db_org_id, 5.0)                                         # spent >= cap
    with pytest.raises(AiCapReachedError) as ei:
        _complete(db, db_org_id)
    assert ei.value.spent_eur == 5.0 and ei.value.cap_eur == 5.0
    assert calls == []                                                 # nessuna chiamata al provider
    # key_test non è mai bloccato né contato
    assert _complete(db, db_org_id, bypass_switch=True) == "ok" and len(calls) == 1
    # end-to-end: 409 con codice e importi
    from app.ai.policy import ensure_ai_allowed
    from app.main import app

    @app.get("/_cap_probe")
    def _probe():
        d = sessionmaker(bind=db.get_bind())()
        try:
            ensure_ai_allowed(d, db_org_id)
        finally:
            d.close()
        return {}

    r = client.get("/_cap_probe")
    assert r.status_code == 409
    body = r.json()
    assert body["code"] == "cap_reached" and "5,00" in body["detail"]


def test_block_below_cap_allows(db, db_org_id, keyed, monkeypatch):
    _fake_litellm(monkeypatch)
    _settings(db, db_org_id, cap=Decimal("5.00"), mode="block")
    _usage(db, db_org_id, 4.99)
    assert _complete(db, db_org_id) == "ok"


def test_previous_month_not_counted(db, db_org_id):
    from app.ai.policy import spent_month_eur
    from app.ai.usage import month_start_rome
    first = month_start_rome(datetime.now(timezone.utc).replace(tzinfo=None))
    _usage(db, db_org_id, 3.0, created_at=first - timedelta(seconds=1))
    _usage(db, db_org_id, 2.0, created_at=first + timedelta(seconds=1))
    assert spent_month_eur(db, db_org_id) == 2.0


def test_unpriced_rows_ignored_in_spent_but_counted(client, db, db_org_id):
    from app.ai.policy import spent_month_eur, unpriced_calls_month
    _usage(db, db_org_id, 1.25)
    _usage(db, db_org_id, 0.1)
    _usage(db, db_org_id, None)
    _usage(db, db_org_id, None)
    _usage(db, db_org_id, None, status="error")                         # un errore non è un consumo
    assert spent_month_eur(db, db_org_id) == 1.35
    assert unpriced_calls_month(db, db_org_id) == 2
    st = client.get("/ai/status").json()
    assert st["spent_month_eur"] == 1.35 and st["unpriced_calls_month"] == 2
    assert st["cap_eur"] is None and st["cap_exceeded"] is False


def test_error_rows_do_not_count_in_spent(db, db_org_id):
    from app.ai.policy import spent_month_eur
    _usage(db, db_org_id, 2.0)
    _usage(db, db_org_id, 9.0, status="error")      # difensivo: anche se avesse un costo
    assert spent_month_eur(db, db_org_id) == 2.0


def test_error_call_is_recorded_without_cost(db, db_engine, db_org_id, keyed, monkeypatch):
    _fake_litellm(monkeypatch, exc=RuntimeError("boom"))
    _settings(db, db_org_id)
    db.add(AiModelPrice(org_id=db_org_id, model=MODEL, input_eur_per_mtok=3, output_eur_per_mtok=15))
    db.commit()
    with pytest.raises(RuntimeError):
        _complete(db, db_org_id)
    with sessionmaker(bind=db_engine)() as s:
        rows = s.query(AiUsage).all()
    assert len(rows) == 1 and rows[0].status == "error" and rows[0].cost_eur is None


def test_job_stops_at_next_batch_on_cap(client, db_engine, db_org_id, keyed, monkeypatch):
    from app.ai.policy import ensure_ai_allowed
    from app.ai.sentiment import get_sentiment_scorer
    from app.api import sentiment as sentiment_api
    from app.main import app
    S = sessionmaker(bind=db_engine)
    with S() as s:
        _settings(s, db_org_id, cap=Decimal("1.00"), mode="block")
        p = Project(name="Cap", org_id=db_org_id); s.add(p); s.flush(); pid = p.id
        for i in range(5):
            s.add(Mention(project_id=pid, channel="tiktok", text=f"testo {i}",
                          published_at=datetime(2026, 7, 1, tzinfo=timezone.utc)))
        s.commit()

    class Scorer:
        backend, batch_size, version, calls = "fake", 1, "fake@cap", 0

        def score(self, texts, db=None, org_id=None):
            ensure_ai_allowed(db, org_id)           # come fa complete() prima del provider
            Scorer.calls += 1
            with S() as s2:                         # il 1° batch consuma tutto il tetto
                _usage(s2, org_id, 1.0)
            return [0.5] * len(texts)

    app.dependency_overrides[get_sentiment_scorer] = lambda: Scorer()
    monkeypatch.setattr(sentiment_api, "_BATCH", 2)
    monkeypatch.setattr(sentiment_api, "_spawn", lambda target: target())
    monkeypatch.setattr(sentiment_api, "_SESSION_FACTORY", S)
    assert client.post(f"/projects/{pid}/sentiment/enrich").status_code == 202
    st = client.get(f"/projects/{pid}/sentiment/enrich/status").json()
    assert st["status"] == "stopped" and st["stop_reason"] == "cap_reached"
    assert st["done"] == 2 and st["failed"] == 0 and Scorer.calls == 1


# ---- permessi ----

def test_admin_cannot_set_cap(raw_client, auth_org, db_engine):
    _add_key(db_engine, auth_org["org_id"])
    raw_client.cookies.set("ri_session", _admin_cookie(db_engine, auth_org["org_id"]))
    for body in ({"monthly_cap_eur": 10}, {"cap_mode": "block"}, {"monthly_cap_eur": None}):
        r = raw_client.put("/ai/settings", json=body)
        assert r.status_code == 403, body
    # ma può accendere/spegnere
    r = raw_client.put("/ai/settings", json={"ai_enabled": True})
    assert r.status_code == 200 and r.json()["enabled"] is True
    with sessionmaker(bind=db_engine)() as s:
        row = s.get(OrgAiSettings, auth_org["org_id"])
        assert row.monthly_cap_eur is None and row.cap_mode == "warn"


def test_owner_sets_cap(raw_client, auth_org, db_engine):
    c = _login(raw_client, auth_org)
    r = c.put("/ai/settings", json={"monthly_cap_eur": 25.5, "cap_mode": "block"})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["cap_eur"] == 25.5 and j["cap_mode"] == "block" and j["enabled"] is False
    with sessionmaker(bind=db_engine)() as s:
        row = s.get(OrgAiSettings, auth_org["org_id"])
        assert row.monthly_cap_eur == Decimal("25.50") and row.cap_mode == "block"
        ev = s.query(AuditEvent).filter_by(event="ai.settings").all()
        assert any((e.detail or {}).get("cap_eur") == 25.5 and (e.detail or {}).get("cap_mode") == "block"
                   for e in ev)
    # tetto rimosso
    r = c.put("/ai/settings", json={"monthly_cap_eur": None})
    assert r.status_code == 200 and r.json()["cap_eur"] is None and r.json()["cap_mode"] == "block"


def test_cap_domain_validation(raw_client, auth_org):
    c = _login(raw_client, auth_org)
    assert c.put("/ai/settings", json={"monthly_cap_eur": -1}).status_code == 422
    assert c.put("/ai/settings", json={"cap_mode": "stop"}).status_code == 422
    assert c.put("/ai/settings", json={"monthly_cap_eur": 0}).status_code == 200


def test_put_settings_without_any_field_is_rejected(raw_client, auth_org):
    # a body with no known field (e.g. a client sending the wrong field name) must not be a silent no-op
    c = _login(raw_client, auth_org)
    for bad in ({}, {"enabled": True}):
        r = c.put("/ai/settings", json=bad)
        assert r.status_code == 422, (bad, r.text)

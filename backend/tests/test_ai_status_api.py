import sys
import types
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy.orm import sessionmaker

from app.models import AuditEvent, ProviderKey, User, Session as DbSession
from app.security.passwords import hash_password
from app.security.tokens import new_token


def _login(raw_client, auth_org):
    raw_client.cookies.set("ri_session", auth_org["cookie"])
    return raw_client


def _add_key(db_engine, org_id, provider="anthropic"):
    from app.security.crypto import encrypt
    with sessionmaker(bind=db_engine)() as s:
        s.add(ProviderKey(org_id=org_id, provider=provider, encrypted_key=encrypt("k-test")))
        s.commit()


def test_status_default_off(raw_client, auth_org):
    c = _login(raw_client, auth_org)
    r = c.get("/ai/status")
    assert r.status_code == 200
    j = r.json()
    assert {k: j[k] for k in ("enabled", "has_provider", "providers", "can_manage")} == {
        "enabled": False, "has_provider": False, "providers": [], "can_manage": True}
    assert j["cap_eur"] is None and j["cap_mode"] == "warn" and j["cap_exceeded"] is False
    assert j["spent_month_eur"] == 0 and j["unpriced_calls_month"] == 0


def test_enable_requires_org_key(raw_client, auth_org, db_engine):
    c = _login(raw_client, auth_org)
    r = c.put("/ai/settings", json={"ai_enabled": True})
    assert r.status_code == 422
    assert r.json()["detail"] == "Per accendere l'AI salva prima almeno una chiave."
    _add_key(db_engine, auth_org["org_id"])
    r = c.put("/ai/settings", json={"ai_enabled": True})
    assert r.status_code == 200
    assert r.json()["enabled"] is True and r.json()["providers"] == ["anthropic"]
    assert c.get("/ai/status").json()["enabled"] is True
    # spegnere è sempre possibile
    r = c.put("/ai/settings", json={"ai_enabled": False})
    assert r.status_code == 200 and r.json()["enabled"] is False


def test_env_key_does_not_enable(raw_client, auth_org, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "server-env-key")
    c = _login(raw_client, auth_org)
    assert c.get("/ai/status").json()["has_provider"] is False
    assert c.put("/ai/settings", json={"ai_enabled": True}).status_code == 422


def test_member_cannot_toggle(raw_client, auth_org, db_engine):
    with sessionmaker(bind=db_engine)() as s:
        u = User(org_id=auth_org["org_id"], email="m@t.io", password_hash=hash_password("x"),
                 name="M", role="member", email_verified=True)
        s.add(u); s.flush()
        plain, h = new_token()
        s.add(DbSession(user_id=u.id, token_hash=h, expires_at=datetime.now(timezone.utc) + timedelta(days=1)))
        s.commit()
    raw_client.cookies.set("ri_session", plain)
    assert raw_client.put("/ai/settings", json={"ai_enabled": True}).status_code == 403
    st = raw_client.get("/ai/status")
    assert st.status_code == 200 and st.json()["can_manage"] is False


def test_delete_last_key_turns_off(raw_client, auth_org, db_engine):
    c = _login(raw_client, auth_org)
    _add_key(db_engine, auth_org["org_id"], "anthropic")
    _add_key(db_engine, auth_org["org_id"], "openai")
    assert c.put("/ai/settings", json={"ai_enabled": True}).status_code == 200
    assert c.delete("/settings/llm-keys/anthropic").status_code == 204
    assert c.get("/ai/status").json()["enabled"] is True  # resta una chiave
    assert c.delete("/settings/llm-keys/openai").status_code == 204
    st = c.get("/ai/status").json()
    assert st["enabled"] is False and st["has_provider"] is False
    with sessionmaker(bind=db_engine)() as s:
        ev = [e for e in s.query(AuditEvent).filter_by(event="ai.settings").all()
              if (e.detail or {}).get("reason") == "last_key_deleted"]
    assert len(ev) == 1 and ev[0].detail["enabled"] is False


def test_models_empty_when_off(raw_client, auth_org, db_engine):
    c = _login(raw_client, auth_org)
    _add_key(db_engine, auth_org["org_id"])
    assert c.get("/ai/models").json() == {"default": None, "models": []}
    c.put("/ai/settings", json={"ai_enabled": True})
    body = c.get("/ai/models").json()
    assert body["default"] and body["models"]


def test_key_test_works_when_off(raw_client, auth_org, db_engine, monkeypatch):
    c = _login(raw_client, auth_org)
    _add_key(db_engine, auth_org["org_id"])
    mod = types.ModuleType("litellm")
    mod.completion = lambda **kw: types.SimpleNamespace(
        choices=[types.SimpleNamespace(message=types.SimpleNamespace(content="pong"))])
    monkeypatch.setitem(sys.modules, "litellm", mod)
    assert c.get("/ai/status").json()["enabled"] is False
    r = c.post("/settings/llm-keys/anthropic/test")
    assert r.status_code == 200 and r.json()["ok"] is True and r.json()["code"] == "ok"


def test_settings_audit_event(raw_client, auth_org, db_engine):
    c = _login(raw_client, auth_org)
    _add_key(db_engine, auth_org["org_id"])
    c.put("/ai/settings", json={"ai_enabled": True})
    with sessionmaker(bind=db_engine)() as s:
        evs = s.query(AuditEvent).filter_by(event="ai.settings").all()
    assert len(evs) == 1 and evs[0].detail == {"enabled": True}
    assert evs[0].org_id == auth_org["org_id"]


def test_labels_present():
    from app.security.audit import EVENT_LABEL
    assert EVENT_LABEL["ai.settings"] == "Impostazioni AI"
    assert EVENT_LABEL["ai.prices"] == "Prezzi modelli AI"


def test_key_status_never_env(raw_client, auth_org, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "server-env-key")
    c = _login(raw_client, auth_org)
    rows = {r["provider"]: r for r in c.get("/settings/llm-keys").json()}
    assert rows["openai"]["configured"] is False and rows["openai"]["source"] is None


def test_blank_api_key_refused(monkeypatch, db_engine, db_org_id, ai_on):
    from app.ai.errors import NoProviderConfiguredError
    from app.ingest.ai.llm import complete
    called = []
    mod = types.ModuleType("litellm")
    mod.completion = lambda **kw: called.append(kw)
    monkeypatch.setitem(sys.modules, "litellm", mod)
    monkeypatch.setattr("app.security.keys.resolve_api_key", lambda p, db=None, org_id=None: "   ")
    with sessionmaker(bind=db_engine)() as s:
        with pytest.raises(NoProviderConfiguredError):
            complete([{"role": "user", "content": "x"}], model="openai/gpt-4o", db=s, org_id=db_org_id)
    assert called == []


def test_key_test_error_never_echoes_the_key(raw_client, auth_org, db_engine, monkeypatch):
    c = _login(raw_client, auth_org)
    _add_key(db_engine, auth_org["org_id"])  # the stored key is "k-test"
    mod = types.ModuleType("litellm")

    def boom(**kw):
        raise RuntimeError(f"401 invalid api key: {kw.get('api_key')}")

    mod.completion = boom
    monkeypatch.setitem(sys.modules, "litellm", mod)
    r = c.post("/settings/llm-keys/anthropic/test")
    assert r.status_code == 200 and r.json()["ok"] is False
    assert "k-test" not in r.text

"""Verifica gratuita delle chiavi AI, classificazione degli errori, stato completo e listino prezzi."""
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.ai import key_check
from app.models import AiUsage, ProviderKey

SECRET = "sk-ant-SECRETSECRET1234"


# ---------------------------------------------------------------- classificatore

class _Exc(Exception):
    def __init__(self, msg, status_code=None):
        super().__init__(msg)
        if status_code is not None:
            self.status_code = status_code


class AuthenticationError(Exception):
    pass


class RateLimitError(Exception):
    pass


@pytest.mark.parametrize("status,code", [(200, "ok"), (401, "invalid"), (402, "credit"), (403, "forbidden"),
                                         (404, "model"), (429, "rate"), (500, "unknown")])
def test_classify_by_status(status, code):
    assert key_check.classify(status=status) == code


@pytest.mark.parametrize("exc,code", [
    (_Exc(f"bad key {SECRET}", status_code=401), "invalid"),
    (_Exc("Your credit balance is too low", status_code=400), "credit"),
    (_Exc("You exceeded your current quota", status_code=429), "credit"),
    (_Exc("nope", status_code=403), "forbidden"),
    (_Exc("x", status_code=404), "model"),
    (AuthenticationError(f"invalid x-api-key {SECRET}"), "invalid"),
    (RateLimitError("slow down"), "rate"),
    (httpx.ConnectTimeout("timeout"), "network"),
    (httpx.ConnectError("refused"), "network"),
    (TimeoutError(), "network"),
    (RuntimeError("401 unauthorized"), "invalid"),
    (RuntimeError("The model `foo` does not exist"), "model"),
    (RuntimeError("boh"), "unknown"),
])
def test_classify_exceptions(exc, code):
    assert key_check.classify(exc=exc) == code


@pytest.mark.parametrize("code", ["ok", "invalid", "forbidden", "credit", "rate", "model", "network", "unknown"])
def test_messages_are_italian_and_never_echo_the_key(code):
    msg = key_check.message_for(code, "anthropic", "auth")
    assert msg and SECRET not in msg and "http" not in msg.lower()
    if code == "invalid":
        assert "Anthropic" in msg and "Chiave rifiutata" in msg
    if code == "credit":
        assert "credito esaurito" in msg


def test_ok_message_includes_openrouter_credit():
    assert "12,50 USD" in key_check.message_for("ok", "openrouter", "auth", 12.5)
    assert key_check.message_for(None, "openrouter") is None


@pytest.mark.parametrize("provider,key,ok", [
    ("anthropic", "sk-ant-abc", True), ("anthropic", "sk-or-abc", False),
    ("openrouter", "sk-or-v1-abc", True), ("openrouter", "sk-abc", False),
    ("openai", "sk-proj-abc", True), ("openai", "sk-ant-abc", False), ("openai", "sk-or-abc", False),
    ("gemini", "AIzaSyabc", True), ("gemini", "sk-abc", False), ("gemini", None, None),
])
def test_format_ok(provider, key, ok):
    assert key_check.format_ok(provider, key) is ok


# ---------------------------------------------------------------- verifica per provider

def _fake(monkeypatch, status=200, body=None, exc=None):
    calls = []

    def fake(url, headers, timeout=10.0):
        calls.append((url, headers, timeout))
        if exc is not None:
            raise exc
        return status, body
    monkeypatch.setattr(key_check, "http_get", fake)
    return calls


@pytest.mark.parametrize("provider,url,header", [
    ("anthropic", "https://api.anthropic.com/v1/models", "x-api-key"),
    ("openai", "https://api.openai.com/v1/models", "Authorization"),
    ("openrouter", "https://openrouter.ai/api/v1/auth/key", "Authorization"),
    ("gemini", "https://generativelanguage.googleapis.com/v1beta/models", "x-goog-api-key"),
])
def test_check_key_uses_listing_endpoint_with_key_in_header(monkeypatch, provider, url, header):
    calls = _fake(monkeypatch, 200, {"data": []})
    res = key_check.check_key(provider, "THEKEY123")
    assert res["code"] == "ok"
    (u, h, t), = calls
    assert u == url and "THEKEY123" not in u and t == 10.0
    assert "THEKEY123" in h[header]
    if provider == "anthropic":
        assert h["anthropic-version"] == "2023-06-01"


def test_check_key_openrouter_credit(monkeypatch):
    _fake(monkeypatch, 200, {"data": {"limit": 20, "usage": 7.5, "limit_remaining": 12.5}})
    assert key_check.check_key("openrouter", "k") == {"code": "ok", "credit_usd": 12.5}
    _fake(monkeypatch, 200, {"data": {"limit": 20, "usage": 20, "limit_remaining": 0}})
    assert key_check.check_key("openrouter", "k")["code"] == "credit"
    _fake(monkeypatch, 200, {"data": {"limit": None, "limit_remaining": None}})
    assert key_check.check_key("openrouter", "k") == {"code": "ok", "credit_usd": None}


def test_check_key_errors(monkeypatch):
    _fake(monkeypatch, 401, {"error": "invalid"})
    assert key_check.check_key("openai", "k")["code"] == "invalid"
    _fake(monkeypatch, exc=httpx.ReadTimeout("t"))
    assert key_check.check_key("openai", "k")["code"] == "network"
    _fake(monkeypatch, exc=RuntimeError("strano"))
    assert key_check.check_key("openai", "k")["code"] == "network"


# ---------------------------------------------------------------- API

def test_put_verifies_and_survives_network_down(client):
    # rete disabilitata (fixture di conftest): il salvataggio riesce, auth.code = network
    r = client.put("/settings/llm-keys/anthropic", json={"key": SECRET})
    assert r.status_code == 200
    st = r.json()
    assert st["configured"] is True and st["format_ok"] is True and st["same_as"] == []
    assert st["auth"]["ok"] is False and st["auth"]["code"] == "network"
    assert st["auth"]["message"] == "Impossibile raggiungere il servizio." and st["auth"]["at"]
    assert st["request"] is None
    assert SECRET not in r.text


def test_put_ok_and_verify_rejected(client, monkeypatch):
    _fake(monkeypatch, 200, {"data": []})
    st = client.put("/settings/llm-keys/anthropic", json={"key": SECRET}).json()
    assert st["auth"]["ok"] is True and st["auth"]["code"] == "ok"
    _fake(monkeypatch, 401, {"error": {"message": f"invalid {SECRET}"}})
    r = client.post("/settings/llm-keys/anthropic/verify")
    assert r.status_code == 200
    st = r.json()
    assert st["provider"] == "anthropic" and st["auth"]["ok"] is False and st["auth"]["code"] == "invalid"
    assert SECRET not in r.text
    listed = {x["provider"]: x for x in client.get("/settings/llm-keys").json()}
    assert listed["anthropic"]["auth"]["code"] == "invalid"


def test_verify_without_key_is_422(client):
    assert client.post("/settings/llm-keys/gemini/verify").status_code == 422


def test_verify_openrouter_reports_credit(client, monkeypatch):
    _fake(monkeypatch, 200, {"data": {"limit_remaining": 3.456}})
    client.put("/settings/llm-keys/openrouter", json={"key": "sk-or-v1-xyz"})
    st = client.post("/settings/llm-keys/openrouter/verify").json()
    assert st["auth"]["ok"] is True and st["auth"]["credit_usd"] == 3.46
    assert "3,46 USD" in st["auth"]["message"]


def test_same_as_and_format(client):
    client.put("/settings/llm-keys/anthropic", json={"key": "AIzaSAMEKEY9999"})
    client.put("/settings/llm-keys/gemini", json={"key": "AIzaSAMEKEY9999"})
    client.put("/settings/llm-keys/openai", json={"key": "sk-proj-other"})
    rows = {x["provider"]: x for x in client.get("/settings/llm-keys").json()}
    assert rows["anthropic"]["same_as"] == ["Google Gemini"] and rows["anthropic"]["format_ok"] is False
    assert rows["gemini"]["same_as"] == ["Anthropic (Claude)"] and rows["gemini"]["format_ok"] is True
    assert rows["openai"]["same_as"] == [] and rows["openrouter"]["format_ok"] is None
    assert rows["openrouter"]["auth"] is None and rows["openrouter"]["request"] is None


def test_replacing_key_resets_checks(client, monkeypatch, db):
    _fake(monkeypatch, 200, {"data": []})
    client.put("/settings/llm-keys/openai", json={"key": "sk-proj-1"})
    monkeypatch.setattr("app.api.settings.complete", lambda *a, **k: "pong")
    assert client.post("/settings/llm-keys/openai/test").json()["code"] == "ok"
    seen = []

    def fake(url, headers, timeout=10.0):
        # alla nuova verifica i campi della chiave vecchia sono già azzerati
        db.expire_all()
        row = db.query(ProviderKey).filter_by(provider="openai").one()
        seen.append((row.auth_code, row.req_code, row.req_ok, row.req_at))
        return 401, None
    monkeypatch.setattr(key_check, "http_get", fake)
    st = client.put("/settings/llm-keys/openai", json={"key": "sk-proj-2"}).json()
    assert seen == [(None, None, None, None)]
    assert st["auth"]["code"] == "invalid" and st["request"] is None


def test_test_endpoint_persists_request(client, monkeypatch):
    client.put("/settings/llm-keys/gemini", json={"key": "AIzaKEY"})

    def boom(*a, **k):
        raise _Exc("credit balance is too low AIzaKEY", status_code=400)
    monkeypatch.setattr("app.api.settings.complete", boom)
    r = client.post("/settings/llm-keys/gemini/test")
    body = r.json()
    assert set(body) == {"ok", "code", "message", "at"}
    assert body["ok"] is False and body["code"] == "credit" and "AIzaKEY" not in r.text
    rows = {x["provider"]: x for x in client.get("/settings/llm-keys").json()}
    assert rows["gemini"]["request"]["code"] == "credit"


def test_ai_status_keys_problem_and_verified(client, monkeypatch):
    st = client.get("/ai/status").json()
    assert st["keys_problem"] is False and st["keys_verified"] == 0
    _fake(monkeypatch, 200, {"data": []})
    client.put("/settings/llm-keys/openai", json={"key": "sk-proj-1"})
    _fake(monkeypatch, 403, None)
    client.put("/settings/llm-keys/anthropic", json={"key": "sk-ant-1"})
    st = client.get("/ai/status").json()
    assert st["keys_problem"] is True and st["keys_verified"] == 1
    # rete giù non è un problema della chiave
    _fake(monkeypatch, exc=httpx.ConnectError("x"))
    client.post("/settings/llm-keys/anthropic/verify")
    assert client.get("/ai/status").json()["keys_problem"] is False


# ---------------------------------------------------------------- modello di default

def _set_check(db, org_id, provider, ok, code):
    row = db.get(ProviderKey, (org_id, provider))
    row.auth_ok, row.auth_code, row.auth_at = ok, code, datetime.now(timezone.utc)
    db.commit()


def test_default_model_skips_invalid_provider(db, db_org_id, ai_on, org_key):
    from app.ai.models import resolve_default_model
    from app.config import settings
    org_key("anthropic")
    org_key("openrouter")
    assert resolve_default_model(db, db_org_id) == settings.llm_model  # anthropic
    _set_check(db, db_org_id, "anthropic", False, "invalid")
    assert resolve_default_model(db, db_org_id) == "openrouter/deepseek/deepseek-chat"
    # rete giù / credito: non definitivi → anthropic resta
    _set_check(db, db_org_id, "anthropic", False, "network")
    assert resolve_default_model(db, db_org_id) == settings.llm_model
    # tutti rifiutati: comportamento di prima (mai bloccare per una verifica vecchia)
    _set_check(db, db_org_id, "anthropic", False, "forbidden")
    _set_check(db, db_org_id, "openrouter", False, "invalid")
    assert resolve_default_model(db, db_org_id) == settings.llm_model


def test_default_model_uses_latest_check(db, db_org_id, ai_on, org_key):
    from app.ai.models import resolve_default_model
    from app.config import settings
    org_key("anthropic")
    org_key("openai")
    row = db.get(ProviderKey, (db_org_id, "anthropic"))
    now = datetime.now(timezone.utc)
    row.req_ok, row.req_code, row.req_at = False, "invalid", now - timedelta(hours=1)
    row.auth_ok, row.auth_code, row.auth_at = True, "ok", now  # sistemata dopo
    db.commit()
    assert resolve_default_model(db, db_org_id) == settings.llm_model


# ---------------------------------------------------------------- listino prezzi

def test_list_price_from_catalog(monkeypatch):
    from app.ingest.ai import llm
    catalog = {"anthropic/claude-x": {"input_cost_per_token": 3e-06, "output_cost_per_token": 1.5e-05},
               "deepseek/deepseek-chat": {"input_cost_per_token": 2.7e-07, "output_cost_per_token": 1.1e-06},
               "free/model": {"input_cost_per_token": 0, "output_cost_per_token": 0}}
    monkeypatch.setattr(llm, "_model_cost", lambda: catalog)
    assert llm.list_price_usd_per_mtok("anthropic/claude-x") == (3.0, 15.0)
    assert llm.list_price_usd_per_mtok("openrouter/deepseek/deepseek-chat") == (0.27, 1.1)
    assert llm.list_price_usd_per_mtok("free/model") is None
    assert llm.list_price_usd_per_mtok("nope/nope") is None


def test_prices_include_list_and_used_models(client, db, db_org_id, monkeypatch):
    from app.ai.models import CURATED_MODELS
    from app.ingest.ai import llm
    monkeypatch.setattr(llm, "_model_cost", lambda: {
        "anthropic/claude-sonnet-4-6": {"input_cost_per_token": 3e-06, "output_cost_per_token": 1.5e-05}})
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    db.add_all([
        AiUsage(org_id=db_org_id, feature="insight", model="mistral/used-recent", created_at=now),
        AiUsage(org_id=db_org_id, feature="insight", model="mistral/used-recent", created_at=now),
        AiUsage(org_id=db_org_id, feature="insight", model="anthropic/claude-sonnet-4-6", created_at=now),
        AiUsage(org_id=db_org_id, feature="insight", model="mistral/too-old", created_at=now - timedelta(days=120)),
    ])
    db.commit()
    rows = client.get("/ai/prices").json()
    ids = [r["model"] for r in rows]
    assert ids[:len(CURATED_MODELS)] == [c["id"] for c in CURATED_MODELS]
    assert ids.count("mistral/used-recent") == 1 and "mistral/too-old" not in ids
    assert ids.count("anthropic/claude-sonnet-4-6") == 1
    by = {r["model"]: r for r in rows}
    assert by["anthropic/claude-sonnet-4-6"]["list_input_usd_per_mtok"] == 3.0
    assert by["anthropic/claude-sonnet-4-6"]["list_output_usd_per_mtok"] == 15.0
    assert by["anthropic/claude-sonnet-4-6"]["list_source"] == "litellm"
    assert by["mistral/used-recent"]["list_input_usd_per_mtok"] is None
    assert by["mistral/used-recent"]["list_source"] is None
    assert by["mistral/used-recent"]["input_eur_per_mtok"] is None


def test_prices_with_real_catalog_offline():
    """Il catalogo vero (copia locale inclusa in litellm) conosce almeno un modello curato."""
    from app.ingest.ai.llm import list_price_usd_per_mtok
    lp = list_price_usd_per_mtok("anthropic/claude-sonnet-4-6")
    assert lp is not None and lp[0] > 0 and lp[1] > 0


# ---------------------------------------------------------------- migrazione

def test_migration_adds_columns_idempotently():
    import importlib.util
    import pathlib

    import sqlalchemy as sa
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    path = pathlib.Path(__file__).resolve().parents[1] / "alembic" / "versions" / "kk1f2a3b4c5d_provider_key_checks.py"
    spec = importlib.util.spec_from_file_location("mig_kk1", path)
    mig = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mig)
    assert mig.down_revision == "jj0e1f2a3b4c"
    eng = sa.create_engine("sqlite://")
    with eng.begin() as conn:
        conn.execute(sa.text("CREATE TABLE provider_keys (org_id INTEGER, provider TEXT, encrypted_key TEXT)"))
        ops = Operations(MigrationContext.configure(conn))
        mig.op = ops
        mig.upgrade()
        mig.upgrade()  # seconda volta: nessun errore
        cols = {c["name"] for c in sa.inspect(conn).get_columns("provider_keys")}
    assert {"auth_ok", "auth_code", "auth_at", "auth_credit_usd", "req_ok", "req_code", "req_at"} <= cols


def test_gemini_400_api_key_not_valid_is_invalid():
    from app.ai.key_check import classify
    body = "{'error': {'code': 400, 'message': 'API key not valid. Please pass a valid API key.', 'status': 'INVALID_ARGUMENT'}}"
    assert classify(status=400, text=body) == "invalid"
    assert classify(status=400, text="something else") == "unknown"


def test_prices_do_not_wait_for_the_catalog(client, monkeypatch):
    """Il catalogo non pronto non blocca la richiesta: nessun listino, `list_pending`, e parte il caricamento."""
    from app.ingest.ai import llm
    monkeypatch.setitem(llm._PRICE_CATALOG, "ready", False)
    started = []
    monkeypatch.setattr(llm, "preload_price_catalog", lambda: started.append(1))
    monkeypatch.setattr(llm, "_model_cost", lambda: (_ for _ in ()).throw(AssertionError("non deve caricare")))
    rows = client.get("/ai/prices").json()
    assert rows and all(r["list_pending"] is True and r["list_input_usd_per_mtok"] is None for r in rows)
    assert started == [1]


def test_prices_report_not_pending_when_catalog_ready(client):
    rows = client.get("/ai/prices").json()
    assert all(r["list_pending"] is False for r in rows)

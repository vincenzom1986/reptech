import json
import logging

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.observability import (
    JsonFormatter, RequestContextMiddleware, install_exception_handlers,
    request_id_var,
)


def test_json_formatter_emits_valid_json_with_fields():
    rec = logging.LogRecord("app.x", logging.INFO, __file__, 1, "ciao", None, None)
    token = request_id_var.set("rid-123")
    try:
        out = json.loads(JsonFormatter().format(rec))
    finally:
        request_id_var.reset(token)
    assert out["level"] == "INFO" and out["logger"] == "app.x"
    assert out["msg"] == "ciao" and out["request_id"] == "rid-123"
    assert "ts" in out


def test_json_formatter_includes_exception():
    try:
        raise RuntimeError("boom")
    except RuntimeError:
        import sys
        rec = logging.LogRecord("app.x", logging.ERROR, __file__, 1, "err", None, sys.exc_info())
    out = json.loads(JsonFormatter().format(rec))
    assert "boom" in out["exc"]


def _boom_app() -> FastAPI:
    app = FastAPI()
    app.add_middleware(RequestContextMiddleware)
    install_exception_handlers(app)

    @app.get("/_boom")
    def boom():
        raise RuntimeError("kaboom")

    return app


def test_exception_handler_returns_clean_500_with_request_id():
    client = TestClient(_boom_app(), raise_server_exceptions=False)
    r = client.get("/_boom")
    assert r.status_code == 500
    body = r.json()
    assert body["detail"] == "Errore interno del server"
    assert body.get("request_id")  # non vuoto
    assert "kaboom" not in r.text and "Traceback" not in r.text  # niente stack al client
    assert r.headers.get("X-Request-ID")

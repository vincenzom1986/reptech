import json
import logging
import time
from contextvars import ContextVar
from datetime import datetime, timezone
from uuid import uuid4

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

logger = logging.getLogger("app.request")

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)
client_ip_var: ContextVar[str | None] = ContextVar("client_ip", default=None)   # per il registro di sicurezza


class RequestIdFilter(logging.Filter):
    """Inietta request_id su ogni record (per il formato leggibile e come fallback)."""
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get() or "-"
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "request_id": getattr(record, "request_id", None) or request_id_var.get(),
        }
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(settings) -> None:
    """Idempotente: configura il root logger. JSON in prod, leggibile in dev."""
    handler = logging.StreamHandler()
    handler.addFilter(RequestIdFilter())
    if settings.is_prod:
        handler.setFormatter(JsonFormatter())
    else:
        handler.setFormatter(logging.Formatter(
            "%(asctime)s %(levelname)s %(name)s [%(request_id)s] %(message)s"))
    root = logging.getLogger()
    root.handlers = [handler]  # rimpiazza (idempotente)
    level = getattr(logging, settings.log_level.strip().upper(), logging.INFO)
    root.setLevel(level)
    # i logger uvicorn propagano al root (un solo formato/handler)
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        lg = logging.getLogger(name)
        lg.handlers = []
        lg.propagate = True
    # httpx/httpcore log request URLs at DEBUG — silence to WARNING so
    # credentials passed as query params (Brandwatch OAuth) never appear in logs.
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)


class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        rid = request.headers.get("X-Request-ID") or uuid4().hex
        request.state.request_id = rid          # fonte affidabile (sopravvive al reset)
        token = request_id_var.set(rid)
        ip_token = client_ip_var.set(request.client.host if request.client else None)
        start = time.monotonic()
        try:
            response = await call_next(request)
            dur_ms = int((time.monotonic() - start) * 1000)
            response.headers["X-Request-ID"] = rid
            logger.info("%s %s %s %dms", request.method, request.url.path,
                        response.status_code, dur_ms)
            return response
        finally:
            request_id_var.reset(token)
            client_ip_var.reset(ip_token)


def install_exception_handlers(app) -> None:
    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception):
        rid = getattr(request.state, "request_id", None)
        token = request_id_var.set(rid)
        try:
            logger.exception("unhandled error")
            return JSONResponse(
                status_code=500,
                content={"detail": "Errore interno del server", "request_id": rid},
                headers={"X-Request-ID": rid} if rid else None,
            )
        finally:
            request_id_var.reset(token)

"""Manuali utente per categoria di utenza (RNF-DOC-OBB-001): RepTech User e RepTech Supervisor.

Il testo sta nei due file Markdown accanto: `user.md` vale per entrambi i profili, `supervisor.md`
aggiunge i capitoli riservati. Il PDF è prodotto al momento, così numeri dell'Help Desk e regole
riportati nel manuale sono sempre quelli configurati.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

from app.config import settings

_DIR = Path(__file__).parent
PROFILES = {"user": "RepTech User", "supervisor": "RepTech Supervisor"}
_MONTHS = ("gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre").split()


def available(role: str) -> list[dict]:
    keys = ["user", "supervisor"] if role in ("admin", "owner") else ["user"]
    return [{"key": k, "title": f"Manuale utente — {PROFILES[k]}", "filename": f"RepTech-manuale-{k}.pdf"} for k in keys]


def markdown(key: str, cfg: dict, today: date | None = None) -> str:
    if key not in PROFILES:
        raise KeyError(key)
    md = (_DIR / "user.md").read_text(encoding="utf-8")
    if key == "supervisor":
        md += (_DIR / "supervisor.md").read_text(encoding="utf-8")
    d = today or date.today()
    hd = cfg["helpdesk"]
    values = {"profile": PROFILES[key], "date": f"{d.day} {_MONTHS[d.month - 1]} {d.year}",
              "tollfree": hd["tollfree"] or "comunicato dall'Help Desk", "hours": hd["hours"],
              "international": hd["international"] or "comunicato dall'Help Desk", "languages": hd["languages"],
              "min_length": settings.password_min_length, "history": settings.password_history,
              "max_age": settings.password_max_age_days, "attempts": settings.login_max_attempts}
    for k, v in values.items():
        md = md.replace("{" + k + "}", str(v))
    return md


def pdf(key: str, cfg: dict) -> bytes:
    from app.reptech.core.rdi.pdf import markdown_to_pdf
    return markdown_to_pdf(markdown(key, cfg), title=f"RepTech — Manuale utente: {PROFILES[key]}")

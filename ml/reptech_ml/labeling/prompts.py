"""Alias di `app.reptech.core.llm_labeler` (prompt versionato condiviso con l'applicazione)."""
import sys

from app.reptech.core import llm_labeler as _core

sys.modules[__name__] = _core

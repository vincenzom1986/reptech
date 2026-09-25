"""Alias di `app.reptech.core.text` (codice condiviso con l'applicazione: stesso oggetto modulo)."""
import sys

from app.reptech.core import text as _core

sys.modules[__name__] = _core

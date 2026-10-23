"""Alias di `app.reptech.core.points` (codice condiviso con l'applicazione: stesso oggetto modulo)."""
import sys

from app.reptech.core import points as _core

sys.modules[__name__] = _core

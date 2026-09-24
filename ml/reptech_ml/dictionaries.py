"""Alias di `app.reptech.core.dictionaries` (codice condiviso con l'applicazione: stesso oggetto modulo)."""
import sys

from app.reptech.core import dictionaries as _core

sys.modules[__name__] = _core

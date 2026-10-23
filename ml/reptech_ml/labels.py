"""Alias di `app.reptech.core.labels` (codice condiviso con l'applicazione: stesso oggetto modulo)."""
import sys

from app.reptech.core import labels as _core

sys.modules[__name__] = _core

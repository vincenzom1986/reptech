"""Alias di `app.reptech.core.metrics` (codice condiviso con l'applicazione: stesso oggetto modulo)."""
import sys

from app.reptech.core import metrics as _core

sys.modules[__name__] = _core

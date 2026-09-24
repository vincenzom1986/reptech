"""Alias di `app.reptech.core.entities` (codice condiviso con l'applicazione: stesso oggetto modulo)."""
import sys

from app.reptech.core import entities as _core

sys.modules[__name__] = _core

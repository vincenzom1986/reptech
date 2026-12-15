"""Progetto «due enti» per le prove della lettura per coppia contenuto + ente (I4, I16, D5–D8, D12).

Lo scenario è in `tests/conformita/scenari.py` (`progetto_due_enti`), così lo usano anche le prove di
conformità e il secondo calcolo indipendente; qui resta il nome usato dalle prove del motore."""
from tests.conformita.scenari import ENTI_DUE, progetto_due_enti
from tests.conformita.scenari import giudizio_per_ente as giudizio

__all__ = ["ENTI_DUE", "giudizio", "progetto_due_enti"]

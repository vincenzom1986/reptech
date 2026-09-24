"""RepTech — training e valutazione offline dei modelli del motore AI (fuori dall'immagine di produzione)."""
import sys
from pathlib import Path

# Dipendenza a senso unico ml → backend: rende importabile `app.*` dal repo senza installarlo
# (CLI lanciata da ml/ o dalla root). In coda al path: un `app` già installato ha la precedenza.
_BACKEND = Path(__file__).resolve().parents[2] / "backend"
if _BACKEND.is_dir() and str(_BACKEND) not in sys.path:
    sys.path.append(str(_BACKEND))

import sys
from pathlib import Path

# Rende importabili `reptech_ml` e il backend (`app.*`) senza installarli.
_ROOT = Path(__file__).resolve().parents[2]
for p in (_ROOT / "ml", _ROOT / "backend"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

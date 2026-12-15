"""Alias di `app.reptech.core.rdi.kit` (il generatore vive nel backend per la «Prova generale» del prodotto).

    python -m reptech_ml.rdi_kit --out <dir> --variant A|B|C
"""
import sys

from app.reptech.core.rdi.kit import *  # noqa: F401,F403,E402  (backend/ è nel path: reptech_ml/__init__.py)
from app.reptech.core.rdi.kit import build_kit, kit_files, main  # noqa: E402

__all__ = ["build_kit", "kit_files", "main"]

if __name__ == "__main__":
    main()

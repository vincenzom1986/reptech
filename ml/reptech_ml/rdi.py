"""Alias di `app.reptech.rdi_cli` (la CLI vive nel backend per essere anche nell'immagine del worker).

    python -m reptech_ml.rdi run --train T --test X --taxonomy J --out D [--no-embedding]
"""
import sys

from app.reptech.rdi_cli import main  # noqa: E402  (backend/ è nel path: reptech_ml/__init__.py)

__all__ = ["main"]

if __name__ == "__main__":
    sys.exit(main())

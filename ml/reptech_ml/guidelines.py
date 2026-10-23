"""Alias di `app.reptech.core.guidelines` (sorgente unica delle linee guida, nel backend)."""
from app.reptech.core.guidelines import *  # noqa: F401,F403
from app.reptech.core.guidelines import render_markdown

if __name__ == "__main__":  # pragma: no cover
    print(render_markdown(), end="")

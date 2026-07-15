from __future__ import annotations

import csv
import io
from typing import Iterable, Iterator

from app.ingest.normalize import FIELD_TYPES

_HEADER = ["id"] + list(FIELD_TYPES)
_CHUNK_ROWS = 500


def mentions_csv_iter(rows: Iterable[dict]) -> Iterator[bytes]:
    """CSV a chunk: RAM costante e primo byte immediato sui dataset grandi.

    `mentions_csv` ne e' derivata → parita' bulk/streaming per costruzione.
    """
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=_HEADER, extrasaction="ignore")
    writer.writeheader()
    pending = 0
    for r in rows:
        writer.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in _HEADER})
        pending += 1
        if pending >= _CHUNK_ROWS:
            yield buf.getvalue().encode("utf-8")
            buf.seek(0)
            buf.truncate(0)
            pending = 0
    tail = buf.getvalue()
    if tail:
        yield tail.encode("utf-8")


def mentions_csv(rows: list[dict]) -> bytes:
    return b"".join(mentions_csv_iter(rows))

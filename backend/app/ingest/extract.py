from __future__ import annotations

import csv as csvmod
import io
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import polars as pl
from charset_normalizer import from_bytes

_DELIMITED = {".csv", ".tsv", ".txt"}
_EXCEL = {".xlsx"}


@dataclass
class ExtractedFile:
    filename: str
    file_format: str  # csv | tsv | xlsx
    encoding: str | None
    delimiter: str | None
    staging_path: str
    warnings: list[str] = field(default_factory=list)


def _detect_encoding(data: bytes) -> str:
    best = from_bytes(data).best()
    return (best.encoding if best else None) or "utf-8"


def _detect_delimiter(text: str) -> str:
    sample = "\n".join(text.splitlines()[:10])
    try:
        dialect = csvmod.Sniffer().sniff(sample, delimiters=",;\t|")
        return dialect.delimiter
    except csvmod.Error:
        return ","


def _header_row_index(counts: list[int]) -> int:
    """Indice della prima riga "larga" (>= 60% del massimo di celle piene).

    Gli export con preambolo (Brandwatch "Mention Data Export" e simili) hanno
    righe di metadati con 1-2 celle prima della riga header vera; senza
    preambolo la riga 0 e' gia' la piu' larga -> ritorna 0 (percorso invariato).
    """
    if not counts:
        return 0
    mx = max(counts)
    if mx <= 0:
        return 0
    for i, c in enumerate(counts):
        if c >= 0.6 * mx:
            return i
    return 0


def _stage_one(filename: str, data: bytes, staging: Path) -> ExtractedFile | None:
    ext = Path(filename).suffix.lower()
    base = Path(filename).name
    target = staging / base
    target.write_bytes(data)
    if ext in _EXCEL:
        return ExtractedFile(base, "xlsx", None, None, str(target))
    if ext in _DELIMITED:
        encoding = _detect_encoding(data)
        text = data.decode(encoding, errors="replace")
        delimiter = "\t" if ext == ".tsv" else _detect_delimiter(text)
        fmt = "tsv" if delimiter == "\t" else "csv"
        return ExtractedFile(base, fmt, encoding, delimiter, str(target))
    target.unlink(missing_ok=True)
    return None


def _extract_zip(data: bytes, staging: Path) -> list[ExtractedFile]:
    out: list[ExtractedFile] = []
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            inner = Path(info.filename).name
            if not inner or inner.startswith("."):
                continue
            ef = _stage_one(inner, zf.read(info), staging)
            if ef is not None:
                out.append(ef)
    return out


def extract_files(uploads: list[tuple[str, bytes]], staging_dir: str) -> list[ExtractedFile]:
    staging = Path(staging_dir)
    staging.mkdir(parents=True, exist_ok=True)
    out: list[ExtractedFile] = []
    for filename, data in uploads:
        if Path(filename).suffix.lower() == ".zip":
            out.extend(_extract_zip(data, staging))
        else:
            ef = _stage_one(filename, data, staging)
            if ef is not None:
                out.append(ef)
    return out


def read_dataframe(ef: ExtractedFile) -> pl.DataFrame:
    if ef.file_format == "xlsx":
        df = pl.read_excel(ef.staging_path)
        return df.with_columns(pl.all().cast(pl.Utf8, strict=False))
    raw = Path(ef.staging_path).read_bytes()
    text = raw.decode(ef.encoding or "utf-8", errors="replace")
    return pl.read_csv(
        io.BytesIO(text.encode("utf-8")),
        separator=ef.delimiter or ",",
        infer_schema_length=0,
    )

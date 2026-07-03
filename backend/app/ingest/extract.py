from __future__ import annotations

import csv as csvmod
import io
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import polars as pl
from charset_normalizer import from_bytes
from openpyxl import load_workbook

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


def _clean_header_names(cells: list) -> list[str]:
    """Nomi colonna dalla riga header: vuoti -> __UNNAMED__{j}, duplicati -> suffisso _2/_3."""
    names: list[str] = []
    used: set[str] = set()
    for j, c in enumerate(cells):
        name = str(c).strip() if c is not None and str(c).strip() else f"__UNNAMED__{j}"
        base, k = name, 1
        while name in used:
            k += 1
            name = f"{base}_{k}"
        used.add(name)
        names.append(name)
    return names


def _looks_like_xlsx(data: bytes) -> bool:
    """True se i bytes sono un contenitore OOXML spreadsheet (xlsx travestito)."""
    if data[:4] != b"PK\x03\x04":
        return False
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            return any(n.startswith("xl/") for n in zf.namelist())
    except zipfile.BadZipFile:
        return False


def _stage_one(filename: str, data: bytes, staging: Path) -> ExtractedFile | None:
    ext = Path(filename).suffix.lower()
    base = Path(filename).name
    target = staging / base
    target.write_bytes(data)
    if ext in _EXCEL:
        return ExtractedFile(base, "xlsx", None, None, str(target))
    if ext in _DELIMITED:
        if _looks_like_xlsx(data):
            return ExtractedFile(
                base, "xlsx", None, None, str(target),
                warnings=[f"Estensione {ext} ma contenuto Excel: letto come xlsx"],
            )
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
        # Peek economico via openpyxl in streaming (read_only): legge SOLO le prime
        # 20 righe senza materializzare l'intero foglio. `pl.read_excel(...,
        # read_options={"n_rows": 20})` e' stato verificato empiricamente e NON
        # e' piu' economico (il motore calamine fa comunque un parse completo del
        # foglio: tempo ~identico a una lettura integrale su file grandi).
        # Apriamo un file-object binario (non il path-stringa): openpyxl valida
        # l'estensione del PATH ("mentions (2).csv" -> InvalidFileException anche
        # se il contenuto e' xlsx reale, caso dello sniffing csv-travestito-da-xlsx
        # sopra) ma bypassa quel controllo quando riceve un oggetto file-like.
        with open(ef.staging_path, "rb") as fh:
            wb = load_workbook(fh, read_only=True)
            try:
                ws = wb.worksheets[0]  # stesso foglio che leggera' pl.read_excel (primo, non la tab attiva)
                peek_rows = list(ws.iter_rows(max_row=20, values_only=True))
            finally:
                wb.close()
        counts = [
            sum(1 for c in row if c is not None and str(c).strip())
            for row in peek_rows
        ]
        h = _header_row_index(counts)
        if h == 0:
            df = pl.read_excel(ef.staging_path)  # percorso attuale: file normali invariati (singola lettura integrale)
        else:
            raw = pl.read_excel(ef.staging_path, has_header=False)
            df = raw.slice(h + 1)
            df.columns = _clean_header_names(list(raw.row(h)))
            ef.warnings.append(f"Rilevato preambolo: saltate {h} righe di intestazione")
        return df.with_columns(pl.all().cast(pl.Utf8, strict=False))
    raw_bytes = Path(ef.staging_path).read_bytes()
    text = raw_bytes.decode(ef.encoding or "utf-8", errors="replace")
    delimiter = ef.delimiter or ","
    parsed = [next(csvmod.reader([line], delimiter=delimiter), []) for line in text.splitlines()[:20]]
    counts = [sum(1 for cell in row if cell.strip()) for row in parsed]
    h = _header_row_index(counts)
    df = pl.read_csv(
        io.BytesIO(text.encode("utf-8")),
        separator=delimiter,
        infer_schema_length=0,
        skip_rows=h,
    )
    if h > 0:
        # Nomi dalla riga header ORIGINALE (non da df.columns): pl.read_csv
        # risolve i duplicati con la propria convenzione (`_duplicated_N`) PRIMA
        # che _clean_header_names giri, disallineando csv da xlsx sugli stessi
        # dati. Usando le celle grezze della riga h, la dedup passa da un unico
        # posto (_clean_header_names) per entrambi i formati.
        df.columns = _clean_header_names(parsed[h])
        ef.warnings.append(f"Rilevato preambolo: saltate {h} righe di intestazione")
    return df

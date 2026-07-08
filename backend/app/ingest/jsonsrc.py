"""Parsing e flatten dei file JSON/NDJSON (export Apify e simili).

Regole (dai file reali TikTok/LinkedIn):
- unione delle chiavi su TUTTI i record (schema drift nello stesso file);
- dict annidati -> dot-notation; liste di scalari -> join ", ";
- liste di dict tutte con "name" -> join dei name non vuoti; altre -> json.dumps;
- tutti i valori stringificati (None preservato) -> DataFrame interamente Utf8,
  cosi' Polars non inciampa sui tipi misti e coerce_value fa il resto.
"""
import json

import polars as pl


def parse_json_records(text: str) -> tuple[list[dict], list[str]]:
    """Array JSON o NDJSON -> (records dict, warnings). ValueError se vuoto/illeggibile."""
    warnings: list[str] = []
    stripped = text.strip()
    items: list = []
    try:
        parsed = json.loads(stripped)
        items = parsed if isinstance(parsed, list) else [parsed]
    except json.JSONDecodeError:
        for line in stripped.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                items.append(json.loads(line))
            except json.JSONDecodeError:
                raise ValueError("Contenuto JSON non riconosciuto (né array né NDJSON)")
    records = [r for r in items if isinstance(r, dict)]
    skipped = len(items) - len(records)
    if skipped:
        warnings.append(f"{skipped} record non-oggetto saltati")
    if not records:
        raise ValueError("Nessun record JSON nel file")
    return records, warnings


def _flatten_value(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, dict):  # gestito da _flatten_record, difensivo
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if isinstance(value, list):
        if all(isinstance(x, dict) for x in value) and value and all("name" in x for x in value):
            names = [str(x["name"]).strip() for x in value if str(x.get("name") or "").strip()]
            return ", ".join(names) if names else None
        if all(not isinstance(x, (dict, list)) for x in value):
            return ", ".join(str(x) for x in value if x is not None)
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return str(value)


def _flatten_record(record: dict, prefix: str = "") -> dict[str, str | None]:
    out: dict[str, str | None] = {}
    for key, value in record.items():
        name = f"{prefix}{key}"
        if isinstance(value, dict):
            out.update(_flatten_record(value, prefix=f"{name}."))
        else:
            out[name] = _flatten_value(value)
    return out


def flatten_json_records(records: list[dict]) -> pl.DataFrame:
    flat = [_flatten_record(r) for r in records]
    columns: list[str] = []
    for row in flat:  # unione chiavi, ordine di prima apparizione
        for k in row:
            if k not in columns:
                columns.append(k)
    data = [{c: row.get(c) for c in columns} for row in flat]
    return pl.DataFrame(data, schema={c: pl.Utf8 for c in columns})

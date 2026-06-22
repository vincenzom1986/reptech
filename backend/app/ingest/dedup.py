from __future__ import annotations


def dedup_key(record: dict) -> str | None:
    ext = record.get("external_id")
    if ext:
        return f"ext:{ext}"
    url = record.get("url")
    if url:
        return f"url:{url}"
    return None


def dedup(records: list[dict], existing_keys: set[str]) -> tuple[list[dict], int]:
    seen = set(existing_keys)
    kept: list[dict] = []
    skipped = 0
    for record in records:
        key = dedup_key(record)
        if key is not None and key in seen:
            skipped += 1
            continue
        if key is not None:
            seen.add(key)
        kept.append(record)
    return kept, skipped

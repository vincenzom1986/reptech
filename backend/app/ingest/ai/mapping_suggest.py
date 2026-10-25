from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, Callable, Protocol

from app.ingest.normalize import FIELD_TYPES

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

_JSON_BLOCK = re.compile(r"\{.*\}", re.DOTALL)


class MappingSuggester(Protocol):
    def suggest(
        self, headers: list[str], sample_rows: list[dict], unresolved: list[str],
        db: "Session | None" = None, org_id: int | None = None,
    ) -> dict[str, str | None]: ...


class FakeMappingSuggester:
    def __init__(self, mapping: dict[str, str | None]) -> None:
        self._mapping = mapping

    def suggest(self, headers, sample_rows, unresolved, db=None, org_id=None):
        return {col: self._mapping.get(col) for col in unresolved}


def _extract_json(raw: str) -> dict:
    match = _JSON_BLOCK.search(raw)
    if not match:
        return {}
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return {}


def mapping_prompt(headers, sample_rows, unresolved, valid_fields: set[str] | None = None) -> str:
    fields = ", ".join(sorted(valid_fields or set(FIELD_TYPES)))
    samples = json.dumps(sample_rows[:3], ensure_ascii=False)
    cols = ", ".join(unresolved)
    return (
        "Sei un assistente che mappa le colonne di un export di social listening "
        "verso uno schema canonico di 'mention'.\n"
        f"Campi canonici ammessi: {fields}.\n"
        f"Colonne da mappare: {cols}.\n"
        f"Tutte le intestazioni del file: {', '.join(headers)}.\n"
        f"Righe campione (JSON): {samples}.\n"
        "Rispondi SOLO con un oggetto JSON {colonna: campo_canonico|null}. "
        "Usa null se nessun campo canonico è adatto."
    )


def build_messages(headers, sample_rows, unresolved, valid_fields: set[str] | None = None) -> list[dict]:
    """Messaggi del suggerimento di mapping: usati dall'azione vera E dalla stima del costo."""
    return [{"role": "user", "content": mapping_prompt(headers, sample_rows, unresolved, valid_fields)}]


class LiteLLMMappingSuggester:
    def __init__(
        self,
        complete_fn: Callable[..., str] | None = None,
        valid_fields: set[str] | None = None,
    ) -> None:
        self._complete = complete_fn
        self._valid = valid_fields or set(FIELD_TYPES)

    def _complete_fn(self) -> Callable[..., str]:
        if self._complete is not None:
            return self._complete
        from app.ingest.ai.llm import complete

        return complete

    def _build_prompt(self, headers, sample_rows, unresolved) -> str:
        return mapping_prompt(headers, sample_rows, unresolved, self._valid)

    def _parse(self, raw: str, unresolved: list[str]) -> dict[str, str | None]:
        data = _extract_json(raw)
        out: dict[str, str | None] = {}
        for col in unresolved:
            field = data.get(col)
            out[col] = field if field in self._valid else None
        return out

    def suggest(self, headers, sample_rows, unresolved, db=None, org_id=None):
        raw = self._complete_fn()(build_messages(headers, sample_rows, unresolved, self._valid),
                                  db=db, org_id=org_id)
        return self._parse(raw, unresolved)

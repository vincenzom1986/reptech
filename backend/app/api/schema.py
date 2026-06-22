from fastapi import APIRouter

from app.ingest.normalize import FIELD_DESCRIPTIONS, FIELD_TYPES

router = APIRouter(tags=["schema"])


@router.get("/schema/fields")
def list_schema_fields() -> list[dict]:
    return [
        {
            "field": field,
            "type": FIELD_TYPES[field],
            "description": FIELD_DESCRIPTIONS.get(field, ""),
        }
        for field in FIELD_TYPES
    ]

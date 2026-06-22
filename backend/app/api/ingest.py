import json

import polars as pl
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.ingest.normalize import FIELD_TYPES, normalize_dataframe
from app.models import Dataset, Mention, Project
from app.schemas.dataset import IngestResult

router = APIRouter(tags=["ingest"])


@router.post(
    "/projects/{project_id}/ingest/csv",
    response_model=IngestResult,
    status_code=status.HTTP_201_CREATED,
)
def ingest_csv(
    project_id: int,
    file: UploadFile = File(...),
    mapping: str = Form(...),
    db: Session = Depends(get_db),
) -> IngestResult:
    if db.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")

    try:
        mapping_dict: dict[str, str] = json.loads(mapping)
    except json.JSONDecodeError:
        raise HTTPException(status_code=422, detail="mapping must be valid JSON")

    raw_bytes = file.file.read()
    try:
        df = pl.read_csv(raw_bytes, infer_schema_length=0)  # read everything as str
    except Exception as exc:  # noqa: BLE001 - surface parse errors to the client
        raise HTTPException(status_code=422, detail=f"Could not parse CSV: {exc}")

    records = normalize_dataframe(df, mapping_dict)

    dataset = Dataset(project_id=project_id, filename=file.filename or "upload.csv")
    db.add(dataset)
    db.flush()

    canonical_keys = set(FIELD_TYPES.keys())
    rows_ok = 0
    rows_skipped = 0
    for record in records:
        has_value = any(record.get(k) is not None for k in canonical_keys)
        if not has_value:
            rows_skipped += 1
            continue
        fields = {k: v for k, v in record.items() if k in canonical_keys}
        db.add(Mention(project_id=project_id, dataset_id=dataset.id, raw=record["raw"], **fields))
        rows_ok += 1

    dataset.rows_total = len(records)
    dataset.rows_ok = rows_ok
    dataset.rows_skipped = rows_skipped
    db.commit()
    db.refresh(dataset)

    return IngestResult(
        dataset_id=dataset.id,
        rows_total=dataset.rows_total,
        rows_ok=dataset.rows_ok,
        rows_skipped=dataset.rows_skipped,
    )

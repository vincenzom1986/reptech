from datetime import datetime

from pydantic import BaseModel, ConfigDict


class IngestResult(BaseModel):
    dataset_id: int
    rows_total: int
    rows_ok: int
    rows_skipped: int


class DatasetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    source_tool: str | None
    rows_total: int
    rows_ok: int
    rows_skipped: int
    status: str
    created_at: datetime

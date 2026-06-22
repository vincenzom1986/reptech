from pydantic import BaseModel


class IngestResult(BaseModel):
    dataset_id: int
    rows_total: int
    rows_ok: int
    rows_skipped: int

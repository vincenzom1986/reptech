from pydantic import BaseModel


class ColumnProposalOut(BaseModel):
    column: str
    canonical_field: str | None
    confidence: float
    source: str
    demoted_for: str | None = None


class AiMappingRequest(BaseModel):
    mapping: dict[str, str | None]


class FilePreview(BaseModel):
    dataset_id: int
    filename: str
    file_format: str | None
    encoding: str | None
    delimiter: str | None
    granularity: str
    fingerprint: str
    source_tool: str | None
    will_skip: bool
    proposed_mapping: list[ColumnProposalOut]
    sample_rows: list[dict]
    warnings: list[str]


class IngestPreview(BaseModel):
    upload_id: str
    files: list[FilePreview]


class ConfirmFileItem(BaseModel):
    dataset_id: int
    mapping: dict[str, str]
    source_tool: str | None = None


class ConfirmPayload(BaseModel):
    upload_id: str
    files: list[ConfirmFileItem]


class IngestResultItem(BaseModel):
    dataset_id: int
    filename: str
    status: str
    rows_total: int
    rows_ok: int
    rows_skipped: int
    warnings: list[str]


class IngestResults(BaseModel):
    results: list[IngestResultItem]

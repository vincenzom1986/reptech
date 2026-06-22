import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.ingest.ai.mapping_suggest import LiteLLMMappingSuggester, MappingSuggester
from app.ingest.classify import classify
from app.ingest.extract import extract_files, read_dataframe
from app.ingest.fingerprint import fingerprint as compute_fingerprint
from app.ingest.mapping import propose_mapping
from app.models import Dataset, MappingTemplate, Project
from app.schemas.ingest import (
    ColumnProposalOut,
    FilePreview,
    IngestPreview,
)

router = APIRouter(tags=["ingest"])


def get_mapping_suggester() -> MappingSuggester:
    return LiteLLMMappingSuggester()


@router.post("/projects/{project_id}/ingest/preview", response_model=IngestPreview)
def ingest_preview(
    project_id: int,
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
    suggester: MappingSuggester = Depends(get_mapping_suggester),
) -> IngestPreview:
    if db.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")

    upload_id = uuid.uuid4().hex
    staging_dir = str(Path(settings.staging_dir) / upload_id)
    uploads = [(f.filename or "upload", f.file.read()) for f in files]
    extracted = extract_files(uploads, staging_dir)

    previews: list[FilePreview] = []
    for ef in extracted:
        try:
            df = read_dataframe(ef)
        except Exception as exc:  # noqa: BLE001 - file rotto: non bloccare gli altri
            ds = Dataset(
                project_id=project_id, filename=ef.filename, status="failed",
                upload_id=upload_id, staging_path=ef.staging_path,
                file_format=ef.file_format, encoding=ef.encoding, delimiter=ef.delimiter,
                warnings=[f"Lettura fallita: {exc}"],
            )
            db.add(ds)
            db.flush()
            previews.append(FilePreview(
                dataset_id=ds.id, filename=ef.filename, file_format=ef.file_format,
                encoding=ef.encoding, delimiter=ef.delimiter, granularity="mention",
                fingerprint="", source_tool=None, will_skip=True,
                proposed_mapping=[], sample_rows=[], warnings=ds.warnings,
            ))
            continue

        headers = df.columns
        sample_rows = df.head(5).to_dicts()
        granularity, reason = classify(headers, sample_rows)
        fp = compute_fingerprint(headers)
        template_row = (
            db.query(MappingTemplate).filter(MappingTemplate.fingerprint == fp).first()
        )
        template = template_row.mapping if template_row else None
        source_tool = template_row.source_tool if template_row else None
        proposals = propose_mapping(headers, sample_rows, template=template, suggester=suggester)
        will_skip = granularity == "aggregate"
        warnings = [] if not will_skip else [f"File aggregato ({reason}) — supportato in M3"]

        ds = Dataset(
            project_id=project_id, filename=ef.filename,
            status="preview", upload_id=upload_id, fingerprint=fp,
            file_format=ef.file_format, encoding=ef.encoding, delimiter=ef.delimiter,
            granularity=granularity, staging_path=ef.staging_path, warnings=warnings,
            source_tool=source_tool,
        )
        db.add(ds)
        db.flush()
        previews.append(FilePreview(
            dataset_id=ds.id, filename=ef.filename, file_format=ef.file_format,
            encoding=ef.encoding, delimiter=ef.delimiter, granularity=granularity,
            fingerprint=fp, source_tool=source_tool, will_skip=will_skip,
            proposed_mapping=[
                ColumnProposalOut(column=p.column, canonical_field=p.canonical_field,
                                  confidence=p.confidence, source=p.source)
                for p in proposals
            ],
            sample_rows=sample_rows, warnings=warnings,
        ))

    db.commit()
    return IngestPreview(upload_id=upload_id, files=previews)

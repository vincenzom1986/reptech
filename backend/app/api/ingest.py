import shutil
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.errors import AiUnavailableError
from app.ai.policy import require_ai_enabled
from app.ai.usage import ai_context
from app.api.analytics import _require_project
from app.api.deps import get_current_user, AuthCtx
from app.config import settings
from app.db import get_db
from app.ingest.ai.mapping_suggest import LiteLLMMappingSuggester, MappingSuggester
from app.ingest.classify import classify
from app.ingest.dedup import dedup, dedup_key
from app.ingest.extract import ExtractedFile, extract_files, read_dataframe
from app.ingest.fingerprint import fingerprint as compute_fingerprint
from app.ingest.mapping import _AI_MAX_COLUMNS, propose_mapping
from app.ingest.normalize import FIELD_TYPES, normalize_dataframe
from app.ingest.source_detect import detect_source_tool
from app.metrics.dedup import dup_cluster_key as _dup_cluster_key
from app.metrics.themes import text_signature
from app.models import Dataset, MappingTemplate, Mention
from app.schemas.ingest import (
    AiMappingRequest,
    ColumnProposalOut,
    ConfirmPayload,
    FilePreview,
    IngestPreview,
    IngestResultItem,
    IngestResults,
)

router = APIRouter(tags=["ingest"])

_INSERT_BATCH = 1000

# Parse del preview in parallelo: calamine (Rust) rilascia il GIL -> i file di
# un batch si parsano davvero in parallelo. Cap conservativo: la memoria di
# picco e' ~N DataFrame simultanei e il container ha 4GB.
_PREVIEW_WORKERS = 3

# Il pool e' per-richiesta: K preview concorrenti = 3K parsing insieme (RAM Kx e
# GIL conteso). Il semaforo e' di MODULO -> il tetto vale per tutte le PREVIEW del
# processo, non per la sola richiesta. NB: il confirm chiama read_dataframe fuori da
# qui, quindi i frame Polars totali restano 3 preview + K confirm.
_PREVIEW_SEMAPHORE = threading.BoundedSemaphore(_PREVIEW_WORKERS)


def get_mapping_suggester() -> MappingSuggester:
    return LiteLLMMappingSuggester()


def _parse_preview_file(ef: ExtractedFile) -> dict:
    """Fase PURA del preview (niente db): parse + classificazione + fingerprint.

    Il DataFrame muore qui dentro: tornano solo dati piccoli, cosi' la memoria
    di picco resta bounded dai worker e non dalla dimensione del batch.

    Il semaforo (`with`, cosi' il permesso torna anche se il parse solleva) tiene
    il tetto sul processo: la fase DB resta fuori, sequenziale e invariata."""
    with _PREVIEW_SEMAPHORE:
        try:
            df = read_dataframe(ef)
        except Exception as exc:  # noqa: BLE001 - file rotto: non bloccare gli altri
            return {"error": str(exc)}
        headers = df.columns
        sample_rows = df.head(5).to_dicts()
        granularity, reason = classify(headers, sample_rows)
        return {
            "headers": headers, "sample_rows": sample_rows,
            "granularity": granularity, "reason": reason,
            "fingerprint": compute_fingerprint(headers),
        }


@router.post("/projects/{project_id}/ingest/preview", response_model=IngestPreview)
def ingest_preview(
    project_id: int,
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
) -> IngestPreview:
    project = _require_project(db, project_id, ctx)

    upload_id = uuid.uuid4().hex
    staging_dir = str(Path(settings.staging_dir) / upload_id)
    uploads = [(f.filename or "upload", f.file.read()) for f in files]
    extracted = extract_files(uploads, staging_dir)

    with ThreadPoolExecutor(max_workers=_PREVIEW_WORKERS) as pool:
        parsed = list(pool.map(_parse_preview_file, extracted))  # ordine preservato

    previews: list[FilePreview] = []
    for ef, res in zip(extracted, parsed):
        if "error" in res:
            ds = Dataset(
                project_id=project_id, filename=ef.filename, status="failed",
                upload_id=upload_id, staging_path=ef.staging_path,
                file_format=ef.file_format, encoding=ef.encoding, delimiter=ef.delimiter,
                warnings=[*ef.warnings, f"Lettura fallita: {res['error']}"],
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

        headers = res["headers"]
        sample_rows = res["sample_rows"]
        granularity, reason = res["granularity"], res["reason"]
        fp = res["fingerprint"]
        template_row = (
            db.query(MappingTemplate)
            .filter(MappingTemplate.org_id == project.org_id, MappingTemplate.fingerprint == fp)
            .first()
        )
        template = template_row.mapping if template_row else None
        source_tool = (template_row.source_tool if template_row else None) or detect_source_tool(headers)
        # Mai AI in automatico: le colonne non riconosciute restano "unmapped" e
        # l'utente decide se chiedere il suggerimento (endpoint ai-mapping).
        proposals = propose_mapping(headers, sample_rows, template=template, suggester=None,
                                    db=db, org_id=project.org_id)
        will_skip = granularity == "aggregate"
        warnings = list(ef.warnings)
        if will_skip:
            warnings.append(f"File aggregato ({reason}) — supportato in M3")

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
                                  confidence=p.confidence, source=p.source,
                                  demoted_for=p.demoted_for)
                for p in proposals
            ],
            sample_rows=sample_rows, warnings=warnings,
        ))

    db.commit()
    return IngestPreview(upload_id=upload_id, files=previews)


def select_mapping_input(db: Session, project_id: int, dataset_id: int,
                         mapping: dict) -> tuple[list[str], list[dict], list[str]] | None:
    """(intestazioni, righe campione, colonne da suggerire) del mapping AI: stessa selezione per
    l'azione vera e per la stima. 404 se il dataset non è in anteprima; None (nessuna colonna
    senza campo) → nessuna chiamata LLM."""
    ds = db.get(Dataset, dataset_id)
    if ds is None or ds.project_id != project_id or ds.status != "preview":
        raise HTTPException(status_code=404, detail="Dataset not found")
    unresolved = [c for c, f in mapping.items() if f is None][:_AI_MAX_COLUMNS]
    if not unresolved:
        return None
    ef = ExtractedFile(
        filename=ds.filename, file_format=ds.file_format or "csv",
        encoding=ds.encoding, delimiter=ds.delimiter,
        staging_path=ds.staging_path or "",
    )
    res = _parse_preview_file(ef)
    if "error" in res:
        raise HTTPException(status_code=502, detail="Suggerimento AI non disponibile")
    headers = res["headers"]
    return headers, res["sample_rows"], [c for c in unresolved if c in headers]


@router.post(
    "/projects/{project_id}/ingest/datasets/{dataset_id}/ai-mapping",
    response_model=list[ColumnProposalOut],
)
def ingest_ai_mapping(
    project_id: int,
    dataset_id: int,
    payload: AiMappingRequest,
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
    _ai: AuthCtx = Depends(require_ai_enabled),
    suggester: MappingSuggester = Depends(get_mapping_suggester),
) -> list[ColumnProposalOut]:
    """Suggerimento AI esplicito per le sole colonne ancora senza campo."""
    _require_project(db, project_id, ctx)
    selected = select_mapping_input(db, project_id, dataset_id, payload.mapping)
    if selected is None:
        return []
    headers, sample_rows, unresolved = selected
    try:
        with ai_context("mapping", project_id=project_id, user_id=ctx.user.id):
            ai_map = suggester.suggest(
                headers, sample_rows, unresolved, db=db, org_id=ctx.org_id,
            )
    except AiUnavailableError:
        raise
    except Exception:  # noqa: BLE001
        raise HTTPException(status_code=502, detail="Suggerimento AI non disponibile")
    return [
        ColumnProposalOut(column=c, canonical_field=f, confidence=0.6, source="ai")
        for c, f in ai_map.items()
        if c in unresolved and f in FIELD_TYPES
    ]


def after_ingest(db: Session, project, dataset_ids: list[int], org_id: int | None) -> None:
    """Passaggi dopo il commit di nuove mention (file caricati o fonti automatiche): duplicati,
    temi e brand materializzati, metrics_daily, warmer della cache, arricchimento RepTech."""
    project_id = project.id
    from app.metrics.dedup import recompute_duplicates
    recompute_duplicates(db, project_id, dataset_ids)

    from app.metrics.theme_store import append_assignments
    append_assignments(db, project_id, dataset_ids)

    from app.metrics.brand_store import append_brand_assignments
    append_brand_assignments(db, project_id, dataset_ids)

    from app.metrics.daily_store import rebuild_metrics_daily
    rebuild_metrics_daily(db, project_id)

    from app.metrics import warmer
    warmer.enqueue(project_id, "ingest")

    if project.kind == "reptech" and dataset_ids:
        from app.api.reptech_jobs import start_enrichment_background
        start_enrichment_background(project_id, org_id)


def existing_dedup_keys(db: Session, project_id: int) -> set[str]:
    keys: set[str] = set()
    for (ext_id, url) in db.execute(
        select(Mention.external_id, Mention.url).where(Mention.project_id == project_id)
    ):
        if ext_id:
            keys.add(f"ext:{ext_id}")
        elif url:
            keys.add(f"url:{url}")
    return keys


@router.post("/projects/{project_id}/ingest/confirm", response_model=IngestResults)
def ingest_confirm(
    project_id: int,
    payload: ConfirmPayload,
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
) -> IngestResults:
    project = _require_project(db, project_id, ctx)
    org_id = project.org_id

    canonical_keys = set(FIELD_TYPES)
    results: list[IngestResultItem] = []
    done_dataset_ids: list[int] = []

    # Carica una volta sola le chiavi di dedup già presenti nel progetto; verrà
    # aggiornato in-memory dopo ogni file confermato così il dedup funziona
    # anche tra file diversi dello stesso upload (dedup "dentro il batch").
    existing_keys = existing_dedup_keys(db, project_id)

    for item in payload.files:
        ds = db.get(Dataset, item.dataset_id)
        if ds is None or ds.project_id != project_id or ds.upload_id != payload.upload_id:
            raise HTTPException(status_code=404, detail="Dataset not found for upload")

        if ds.granularity == "aggregate":
            ds.status = "skipped"
            db.add(ds)
            results.append(IngestResultItem(
                dataset_id=ds.id, filename=ds.filename, status="skipped",
                rows_total=0, rows_ok=0, rows_skipped=0,
                warnings=ds.warnings or [],
            ))
            continue

        ef = ExtractedFile(
            filename=ds.filename, file_format=ds.file_format or "csv",
            encoding=ds.encoding, delimiter=ds.delimiter,
            staging_path=ds.staging_path or "",
        )
        try:
            df = read_dataframe(ef)
            records = normalize_dataframe(df, item.mapping, thread_fields=project.kind != "reptech")
        except Exception as exc:  # noqa: BLE001
            ds.status = "failed"
            ds.warnings = (ds.warnings or []) + [f"Normalizzazione fallita: {exc}"]
            db.add(ds)
            results.append(IngestResultItem(
                dataset_id=ds.id, filename=ds.filename, status="failed",
                rows_total=0, rows_ok=0, rows_skipped=0, warnings=ds.warnings,
            ))
            continue

        valid = [r for r in records if any(r.get(k) is not None for k in canonical_keys)]
        invalid_count = len(records) - len(valid)

        kept, dup_count = dedup(valid, existing_keys)
        dataset_tool = item.source_tool or ds.source_tool
        rows_to_insert: list[dict] = []
        for record in kept:
            fields = {k: v for k, v in record.items() if k in canonical_keys}
            rows_to_insert.append({
                "project_id": project_id, "dataset_id": ds.id, "raw": record["raw"],
                "post_type": record.get("post_type"),
                "dup_cluster_key": _dup_cluster_key(record.get("author_handle"), record.get("text")),
                "text_sig": text_signature(record.get("text")),
                **fields,
                "source_tool": fields.get("source_tool") or dataset_tool,
            })
            key = dedup_key(record)
            if key is not None:
                existing_keys.add(key)
        for i in range(0, len(rows_to_insert), _INSERT_BATCH):
            db.bulk_insert_mappings(Mention, rows_to_insert[i:i + _INSERT_BATCH])

        ds.status = "done"
        done_dataset_ids.append(ds.id)
        ds.mapping = item.mapping
        ds.source_tool = item.source_tool or ds.source_tool
        ds.rows_total = len(records)
        ds.rows_ok = len(kept)
        ds.rows_skipped = invalid_count + dup_count
        ds.warnings = (ds.warnings or []) + (
            [f"{invalid_count} righe non valide"] if invalid_count else []
        ) + ([f"{dup_count} duplicati"] if dup_count else [])
        db.add(ds)

        if ds.fingerprint:
            tpl = db.query(MappingTemplate).filter(
                MappingTemplate.org_id == org_id,
                MappingTemplate.fingerprint == ds.fingerprint,
            ).first()
            if tpl is None:
                tpl = MappingTemplate(
                    org_id=org_id,
                    fingerprint=ds.fingerprint, source_tool=item.source_tool,
                    mapping=item.mapping, sample_headers=list(item.mapping.keys()),
                    times_used=1,
                )
                db.add(tpl)
                db.flush()  # rende visibile il template ai file successivi dello stesso upload
            else:
                tpl.mapping = item.mapping
                tpl.source_tool = item.source_tool or tpl.source_tool
                tpl.times_used += 1
                db.add(tpl)

        results.append(IngestResultItem(
            dataset_id=ds.id, filename=ds.filename, status="done",
            rows_total=ds.rows_total, rows_ok=ds.rows_ok, rows_skipped=ds.rows_skipped,
            warnings=ds.warnings or [],
        ))

    db.commit()
    after_ingest(db, project, done_dataset_ids, ctx.org_id)

    # Cleanup staging dell'upload
    staging_root = Path(settings.staging_dir) / payload.upload_id
    shutil.rmtree(staging_root, ignore_errors=True)
    for ds_id in [i.dataset_id for i in payload.files]:
        ds = db.get(Dataset, ds_id)
        if ds is not None:
            ds.staging_path = None
            db.add(ds)
    db.commit()

    return IngestResults(results=results)

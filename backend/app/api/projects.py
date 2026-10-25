from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.analytics import _require_project
from app.api.deps import get_current_user, AuthCtx
from app.db import get_db
from app.models import (AiInsight, DataSource, FieldRule, Dataset, DictionaryUpload, EntityStats, GeneralTopic, IndexConfig,
                        Interlocution, Mention, MentionBrand, MentionEnrichment, MentionEntity, MentionTheme,
                        MentionPrediction, MetricsDaily, Project, ProjectThemes, ReptechModel, RetentionPolicy,
                        SupervisedEntity, TopicModelRun)
from app.schemas.dataset import DatasetOut
from app.schemas.project import ProjectCreate, ProjectOut, ProjectUpdate

router = APIRouter(prefix="/projects", tags=["projects"])


@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(payload: ProjectCreate, db: Session = Depends(get_db),
                   ctx: AuthCtx = Depends(get_current_user)) -> Project:
    project = Project(name=payload.name, description=payload.description, kind=payload.kind,
                      org_id=ctx.org_id)
    db.add(project)
    db.commit()
    db.refresh(project)
    from app.security import audit
    audit.record(db, "project.create", user=ctx.user, detail={"project_id": project.id, "kind": project.kind})
    db.refresh(project)
    return project


@router.get("", response_model=list[ProjectOut])
def list_projects(db: Session = Depends(get_db),
                  ctx: AuthCtx = Depends(get_current_user)) -> list[Project]:
    return list(db.scalars(select(Project).where(Project.org_id == ctx.org_id).order_by(Project.id.desc())))


def delete_project_cascade(db: Session, project_id: int) -> None:
    # Eliminazione esplicita di TUTTE le tabelle che referenziano il progetto, un solo
    # commit. Non ci si affida a ON DELETE CASCADE: su Postgres solo mention_theme/mention_brand
    # cascano su mention_id, e SU SQLITE le FK non sono applicate affatto → le tabelle
    # materializzate (metrics_daily via project_id senza cascade; mention_theme/brand) vanno
    # cancellate qui, altrimenti il DELETE del progetto viola le FK su Postgres.
    # synchronize_session=False: la sessione non viene riusata (commit immediato) ed evita
    # di caricare le righe in memoria.
    db.query(MetricsDaily).filter(MetricsDaily.project_id == project_id).delete(synchronize_session=False)
    # RepTech: figli prima dei padri (interlocuzioni → arricchimento → enti per mention → dizionari)
    for model in (Interlocution, MentionPrediction, ReptechModel, MentionEnrichment, MentionEntity, EntityStats,
                  SupervisedEntity, DictionaryUpload, GeneralTopic, TopicModelRun):
        db.query(model).filter(model.project_id == project_id).delete(synchronize_session=False)
    db.query(DataSource).filter(DataSource.project_id == project_id).delete(synchronize_session=False)
    db.query(FieldRule).filter(FieldRule.project_id == project_id).delete(synchronize_session=False)
    db.query(RetentionPolicy).filter(RetentionPolicy.project_id == project_id).delete(synchronize_session=False)
    db.query(MentionBrand).filter(MentionBrand.project_id == project_id).delete(synchronize_session=False)
    db.query(MentionTheme).filter(MentionTheme.project_id == project_id).delete(synchronize_session=False)
    db.query(Mention).filter(Mention.project_id == project_id).delete(synchronize_session=False)
    db.query(Dataset).filter(Dataset.project_id == project_id).delete(synchronize_session=False)
    db.query(IndexConfig).filter(IndexConfig.project_id == project_id).delete(synchronize_session=False)
    db.query(AiInsight).filter(AiInsight.project_id == project_id).delete(synchronize_session=False)
    db.query(ProjectThemes).filter(ProjectThemes.project_id == project_id).delete(synchronize_session=False)
    # registro dei consumi AI: le righe restano (consumo dell'org), senza più il progetto
    from app.models import AiUsage
    db.query(AiUsage).filter(AiUsage.project_id == project_id).update(
        {AiUsage.project_id: None}, synchronize_session=False)
    db.query(Project).filter(Project.id == project_id).delete(synchronize_session=False)
    db.commit()


@router.patch("/{project_id}", response_model=ProjectOut)
def rename_project(project_id: int, payload: ProjectUpdate, db: Session = Depends(get_db),
                   ctx: AuthCtx = Depends(get_current_user)) -> Project:
    project = _require_project(db, project_id, ctx)
    project.name = payload.name
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: int, db: Session = Depends(get_db),
                   ctx: AuthCtx = Depends(get_current_user)) -> None:
    p = _require_project(db, project_id, ctx)
    name = p.name
    delete_project_cascade(db, project_id)
    from app.security import audit
    audit.record(db, "project.delete", user=ctx.user, detail={"project_id": project_id, "name": name})


def delete_dataset_cascade(db: Session, dataset_id: int) -> None:
    # RepTech: righe legate alle mention del dataset (su SQLite le FK CASCADE non sono applicate)
    ids = select(Mention.id).where(Mention.dataset_id == dataset_id).scalar_subquery()
    db.query(Interlocution).filter(
        Interlocution.mention_id.in_(ids) | Interlocution.response_mention_id.in_(ids)
    ).delete(synchronize_session=False)
    for model in (MentionPrediction, MentionEnrichment, MentionEntity):
        db.query(model).filter(model.mention_id.in_(ids)).delete(synchronize_session=False)
    db.query(Mention).filter(Mention.dataset_id == dataset_id).delete(synchronize_session=False)
    db.query(Dataset).filter(Dataset.id == dataset_id).delete(synchronize_session=False)
    db.commit()


@router.get("/{project_id}/datasets", response_model=list[DatasetOut])
def list_datasets(project_id: int, db: Session = Depends(get_db),
                  ctx: AuthCtx = Depends(get_current_user)) -> list[DatasetOut]:
    _require_project(db, project_id, ctx)
    datasets = list(db.query(Dataset).filter(Dataset.project_id == project_id).order_by(Dataset.id.desc()))
    # Old API pulls were saved with 0/0 rows: report the real number of stored mentions instead.
    # The correction is applied on copies of the response only; nothing is written to the database.
    empty = [d.id for d in datasets if not d.rows_total and not d.rows_ok]
    counts = {}
    if empty:
        counts = dict(db.query(Mention.dataset_id, func.count(Mention.id))
                      .filter(Mention.dataset_id.in_(empty)).group_by(Mention.dataset_id).all())
    out = []
    for d in datasets:
        item = DatasetOut.model_validate(d)
        if d.id in counts:
            item = item.model_copy(update={"rows_total": counts[d.id], "rows_ok": counts[d.id]})
        out.append(item)
    return out


@router.delete("/{project_id}/datasets/{dataset_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_dataset(project_id: int, dataset_id: int, db: Session = Depends(get_db),
                   ctx: AuthCtx = Depends(get_current_user)) -> None:
    _require_project(db, project_id, ctx)
    ds = db.get(Dataset, dataset_id)
    if ds is None or ds.project_id != project_id:
        raise HTTPException(status_code=404, detail="Dataset not found")
    filename = ds.filename
    n_mentions = db.query(Mention).filter(Mention.dataset_id == dataset_id).count()
    delete_dataset_cascade(db, dataset_id)
    # Self-heal: la cancellazione può far scendere un cluster near-dup sotto la soglia
    # (min_cluster=5); il recompute incrementale è solo additivo → serve un ricalcolo
    # completo per de-marcare le righe rimaste. Azione rara (admin), full-scan accettabile.
    from app.metrics.dedup import recompute_duplicates_full
    recompute_duplicates_full(db, project_id)
    from app.security import audit
    audit.record(db, "dataset.delete", user=ctx.user,
                 detail={"project_id": project_id, "dataset_id": dataset_id,
                         "filename": filename, "mentions": n_mentions})

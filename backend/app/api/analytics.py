import copy

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.metrics.indices import DEFAULT_INDEX_CONFIG
from app.models import IndexConfig, Project
from app.schemas.analytics import IndexConfigOut, IndexConfigUpdate

router = APIRouter(tags=["analytics"])


def _require_project(db: Session, project_id: int) -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


def _get_or_seed_config(db: Session, project_id: int) -> IndexConfig:
    cfg = db.query(IndexConfig).filter(IndexConfig.project_id == project_id).first()
    if cfg is None:
        cfg = IndexConfig(project_id=project_id, config=copy.deepcopy(DEFAULT_INDEX_CONFIG))
        db.add(cfg)
        db.commit()
        db.refresh(cfg)
    return cfg


def _validate_config(config: dict) -> None:
    weights = config.get("visibility_weights")
    if not isinstance(weights, dict):
        raise HTTPException(status_code=422, detail="visibility_weights mancante")
    total = sum(float(weights.get(k, 0.0)) for k in ("reach", "volume", "audience", "amplification"))
    if abs(total - 1.0) > 0.01:
        raise HTTPException(status_code=422, detail=f"i pesi devono sommare a 1.0 (ora {total:.2f})")


@router.get("/projects/{project_id}/index-config", response_model=IndexConfigOut)
def get_index_config(project_id: int, db: Session = Depends(get_db)) -> IndexConfigOut:
    _require_project(db, project_id)
    cfg = _get_or_seed_config(db, project_id)
    return IndexConfigOut(project_id=project_id, config=cfg.config)


@router.put("/projects/{project_id}/index-config", response_model=IndexConfigOut)
def put_index_config(project_id: int, payload: IndexConfigUpdate, db: Session = Depends(get_db)) -> IndexConfigOut:
    _require_project(db, project_id)
    _validate_config(payload.config)
    cfg = _get_or_seed_config(db, project_id)
    cfg.config = payload.config
    db.add(cfg)
    db.commit()
    db.refresh(cfg)
    return IndexConfigOut(project_id=project_id, config=cfg.config)

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.analytics import _require_project
from app.db import get_db
from app.models import AiInsight, Dataset, IndexConfig, Mention, Project, ProjectThemes
from app.schemas.project import ProjectCreate, ProjectOut, ProjectUpdate

router = APIRouter(prefix="/projects", tags=["projects"])


@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(payload: ProjectCreate, db: Session = Depends(get_db)) -> Project:
    project = Project(name=payload.name, description=payload.description)
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


@router.get("", response_model=list[ProjectOut])
def list_projects(db: Session = Depends(get_db)) -> list[Project]:
    return list(db.scalars(select(Project).order_by(Project.id.desc())))


def delete_project_cascade(db: Session, project_id: int) -> None:
    # Niente cascade FK nel DB: eliminazione esplicita in ordine sicuro (mention prima
    # dei dataset), un solo commit. synchronize_session=False perché la sessione non
    # viene riusata dopo (commit immediato) ed evita di caricare le righe in memoria.
    db.query(Mention).filter(Mention.project_id == project_id).delete(synchronize_session=False)
    db.query(Dataset).filter(Dataset.project_id == project_id).delete(synchronize_session=False)
    db.query(IndexConfig).filter(IndexConfig.project_id == project_id).delete(synchronize_session=False)
    db.query(AiInsight).filter(AiInsight.project_id == project_id).delete(synchronize_session=False)
    db.query(ProjectThemes).filter(ProjectThemes.project_id == project_id).delete(synchronize_session=False)
    db.query(Project).filter(Project.id == project_id).delete(synchronize_session=False)
    db.commit()


@router.patch("/{project_id}", response_model=ProjectOut)
def rename_project(project_id: int, payload: ProjectUpdate, db: Session = Depends(get_db)) -> Project:
    project = _require_project(db, project_id)
    project.name = payload.name
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: int, db: Session = Depends(get_db)) -> None:
    _require_project(db, project_id)
    delete_project_cascade(db, project_id)

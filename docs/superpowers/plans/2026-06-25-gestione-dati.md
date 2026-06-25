# Gestione dati · Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Aggiungere l'igiene dei dati: rinominare/eliminare progetti (cascade su tutte le tabelle figlie) ed elencare/eliminare i dataset caricati.

**Architecture:** Hard delete con cascade espliciti in transazione (il DB non ha cascade FK). 4 endpoint REST in `projects.py` + 2 helper di cascade. Frontend: azioni per-progetto nel `ProjectSwitcher` (rinomina inline + elimina con conferma type-the-name) e una nuova lista dataset nel tab Dati. Nessuna migrazione.

**Tech Stack:** FastAPI + SQLAlchemy (backend); React + TS + Vite + vitest (frontend). Test backend `pytest` (SQLite in-memory).

## Global Constraints

- **Hard delete** (righe rimosse davvero), con conferma in UI (per il progetto: digitare il nome). Nessun soft delete/archivio.
- **Cascade espliciti, in transazione, un solo commit** (rollback su errore): per il progetto, `Mention` **prima** di `Dataset` (FK `mention.dataset_id → datasets.id`), poi `IndexConfig`/`AiInsight`/`ProjectThemes`, infine `Project`. Bulk `db.query(Model).filter(...).delete(synchronize_session=False)`.
- Endpoint delete → **204 No Content**; rinomina → 200 `ProjectOut`; 404 via `_require_project` (riuso da `app.api.analytics`). Rinomina è **solo nome** (`ProjectUpdate {name: str}`, la description non si edita).
- Nessuna migrazione (operazioni su tabelle esistenti), nessuna nuova dipendenza. Conferma **inline** (non esiste un primitivo dialog in `components/ui/`). Frontend test = logica pura. Conventional Commits + trailer `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`. Spec: `docs/superpowers/specs/2026-06-25-gestione-dati-design.md`.

---

## File Structure

**Backend (modify):**
- `backend/app/api/projects.py` — endpoint PATCH/DELETE progetto + GET/DELETE dataset + 2 helper cascade.
- `backend/app/schemas/project.py` — `ProjectUpdate`.
- `backend/app/schemas/dataset.py` — `DatasetOut`.
- Test: `backend/tests/test_project_management.py`.

**Frontend (create):**
- `frontend/src/lib/confirmName.ts` (+ `.test.ts`) — `nameMatches`.
- `frontend/src/components/DatasetList.tsx`.

**Frontend (modify):**
- `frontend/src/api.ts` (+ `api.test.ts`) — `Dataset` + 4 funzioni.
- `frontend/src/components/layout/ProjectSwitcher.tsx` — azioni rinomina/elimina.
- `frontend/src/App.tsx` — `onChanged`/refresh + render `DatasetList` + reset progetto corrente.

---

## Task 1: Backend — rinomina + elimina progetto (cascade)

**Files:**
- Modify: `backend/app/schemas/project.py`, `backend/app/api/projects.py`
- Test: `backend/tests/test_project_management.py`

**Interfaces:**
- Consumes: `_require_project` (`app.api.analytics`); modelli `Project/Mention/Dataset/IndexConfig/AiInsight/ProjectThemes`.
- Produces: `delete_project_cascade(db, project_id) -> None`; `PATCH /projects/{id}` → `ProjectOut`; `DELETE /projects/{id}` → 204; `ProjectUpdate {name: str}`.

- [ ] **Step 1: Write the failing tests**

`backend/tests/test_project_management.py`:
```python
from sqlalchemy.orm import sessionmaker

from app.models import AiInsight, Dataset, IndexConfig, Mention, Project, ProjectThemes


def _seed_two_projects(db_engine):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        a = Project(name="A"); b = Project(name="B"); s.add_all([a, b]); s.flush()
        ds = Dataset(project_id=a.id, filename="f.csv"); s.add(ds); s.flush()
        s.add_all([
            Mention(project_id=a.id, dataset_id=ds.id, text="x"),
            IndexConfig(project_id=a.id, config={}),
            AiInsight(project_id=a.id, content={}),
            ProjectThemes(project_id=a.id, themes=[]),
            Mention(project_id=b.id, text="y"),
        ])
        s.commit()
        return a.id, b.id


def test_delete_project_cascades_children_and_spares_others(client, db_engine):
    aid, bid = _seed_two_projects(db_engine)
    r = client.delete(f"/projects/{aid}")
    assert r.status_code == 204
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        assert s.get(Project, aid) is None
        for Model in (Mention, Dataset, IndexConfig, AiInsight, ProjectThemes):
            assert s.query(Model).filter(Model.project_id == aid).count() == 0
        assert s.get(Project, bid) is not None
        assert s.query(Mention).filter(Mention.project_id == bid).count() == 1


def test_rename_project(client, db_engine):
    aid, _ = _seed_two_projects(db_engine)
    r = client.patch(f"/projects/{aid}", json={"name": "Nuovo Nome"})
    assert r.status_code == 200
    assert r.json()["name"] == "Nuovo Nome"


def test_rename_missing_project_404(client):
    assert client.patch("/projects/99999", json={"name": "x"}).status_code == 404


def test_delete_missing_project_404(client):
    assert client.delete("/projects/99999").status_code == 404
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_project_management.py -k "delete_project_cascades or rename_project or _404" -v`
Expected: FAIL (405 Method Not Allowed / no PATCH/DELETE route).

- [ ] **Step 3: Add `ProjectUpdate` schema**

In `backend/app/schemas/project.py`, add:
```python
class ProjectUpdate(BaseModel):
    name: str
```

- [ ] **Step 4: Add the cascade helper + endpoints**

In `backend/app/api/projects.py`, update the imports:
```python
from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.analytics import _require_project
from app.db import get_db
from app.models import AiInsight, Dataset, IndexConfig, Mention, Project, ProjectThemes
from app.schemas.project import ProjectCreate, ProjectOut, ProjectUpdate
```
and append (after the existing `list_projects`):
```python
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
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/test_project_management.py -k "delete_project_cascades or rename_project or _404" -v`
Expected: PASS (4 tests).

- [ ] **Step 6: Commit**

```bash
git add backend/app/schemas/project.py backend/app/api/projects.py backend/tests/test_project_management.py
git commit -m "feat(projects): rinomina (PATCH) + elimina (DELETE) progetto con cascade"
```

---

## Task 2: Backend — lista + elimina dataset (cascade)

**Files:**
- Modify: `backend/app/schemas/dataset.py`, `backend/app/api/projects.py`
- Test: `backend/tests/test_project_management.py` (aggiunge test)

**Interfaces:**
- Consumes: `_require_project`; modelli `Dataset/Mention`.
- Produces: `delete_dataset_cascade(db, dataset_id) -> None`; `GET /projects/{id}/datasets` → `list[DatasetOut]`; `DELETE /projects/{id}/datasets/{dataset_id}` → 204; `DatasetOut`.

- [ ] **Step 1: Write the failing tests**

Append to `backend/tests/test_project_management.py`:
```python
def test_list_datasets(client, db_engine):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P"); s.add(p); s.flush()
        s.add_all([Dataset(project_id=p.id, filename="a.csv"), Dataset(project_id=p.id, filename="b.csv")])
        s.commit(); pid = p.id
    body = client.get(f"/projects/{pid}/datasets").json()
    assert {d["filename"] for d in body} == {"a.csv", "b.csv"}


def test_delete_dataset_cascades_only_its_mentions(client, db_engine):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P"); s.add(p); s.flush()
        d1 = Dataset(project_id=p.id, filename="d1.csv"); d2 = Dataset(project_id=p.id, filename="d2.csv")
        s.add_all([d1, d2]); s.flush()
        s.add_all([
            Mention(project_id=p.id, dataset_id=d1.id, text="a"),
            Mention(project_id=p.id, dataset_id=d1.id, text="b"),
            Mention(project_id=p.id, dataset_id=d2.id, text="c"),
        ])
        s.commit(); pid, d1id, d2id = p.id, d1.id, d2.id
    r = client.delete(f"/projects/{pid}/datasets/{d1id}")
    assert r.status_code == 204
    with Session() as s:
        assert s.get(Dataset, d1id) is None
        assert s.query(Mention).filter(Mention.dataset_id == d1id).count() == 0
        assert s.get(Dataset, d2id) is not None
        assert s.query(Mention).filter(Mention.dataset_id == d2id).count() == 1


def test_delete_dataset_wrong_project_404(client, db_engine):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        a = Project(name="A"); b = Project(name="B"); s.add_all([a, b]); s.flush()
        d = Dataset(project_id=a.id, filename="x.csv"); s.add(d); s.commit()
        bid, did = b.id, d.id
    assert client.delete(f"/projects/{bid}/datasets/{did}").status_code == 404
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_project_management.py -k "datasets or dataset" -v`
Expected: FAIL (no GET/DELETE datasets route).

- [ ] **Step 3: Add `DatasetOut` schema**

Replace `backend/app/schemas/dataset.py` with (keeping `IngestResult`):
```python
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
```

- [ ] **Step 4: Add the dataset endpoints + cascade helper**

In `backend/app/api/projects.py`, add `HTTPException` to the fastapi import and `DatasetOut` to the dataset-schema import:
```python
from fastapi import APIRouter, Depends, HTTPException, status
from app.schemas.dataset import DatasetOut
```
and append:
```python
def delete_dataset_cascade(db: Session, dataset_id: int) -> None:
    db.query(Mention).filter(Mention.dataset_id == dataset_id).delete(synchronize_session=False)
    db.query(Dataset).filter(Dataset.id == dataset_id).delete(synchronize_session=False)
    db.commit()


@router.get("/{project_id}/datasets", response_model=list[DatasetOut])
def list_datasets(project_id: int, db: Session = Depends(get_db)) -> list[Dataset]:
    _require_project(db, project_id)
    return list(db.query(Dataset).filter(Dataset.project_id == project_id).order_by(Dataset.id.desc()))


@router.delete("/{project_id}/datasets/{dataset_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_dataset(project_id: int, dataset_id: int, db: Session = Depends(get_db)) -> None:
    _require_project(db, project_id)
    ds = db.get(Dataset, dataset_id)
    if ds is None or ds.project_id != project_id:
        raise HTTPException(status_code=404, detail="Dataset not found")
    delete_dataset_cascade(db, dataset_id)
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/test_project_management.py -v`
Expected: PASS (all, including Task 1's).

- [ ] **Step 6: Run the full backend suite (no regressions)**

Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: all green.

- [ ] **Step 7: Commit**

```bash
git add backend/app/schemas/dataset.py backend/app/api/projects.py backend/tests/test_project_management.py
git commit -m "feat(projects): lista + elimina dataset con cascade delle mention"
```

---

## Task 3: Frontend — client api.ts + helper `nameMatches`

**Files:**
- Modify: `frontend/src/api.ts` (+ `frontend/src/api.test.ts`)
- Create: `frontend/src/lib/confirmName.ts` (+ `.test.ts`)

**Interfaces:**
- Produces: `interface Dataset {id,filename,source_tool,rows_total,rows_ok,rows_skipped,status,created_at}`; `renameProject(id,name)`, `deleteProject(id)`, `listDatasets(projectId)`, `deleteDataset(projectId,datasetId)`; `nameMatches(input, name) -> boolean`.

- [ ] **Step 1: Write the failing tests**

`frontend/src/lib/confirmName.test.ts`:
```typescript
import { describe, it, expect } from "vitest";
import { nameMatches } from "./confirmName";

describe("nameMatches", () => {
  it("matches exactly after trimming", () => {
    expect(nameMatches("  Brand X ", "Brand X")).toBe(true);
    expect(nameMatches("Brand X", "Brand X")).toBe(true);
  });
  it("rejects partial or empty input", () => {
    expect(nameMatches("Brand", "Brand X")).toBe(false);
    expect(nameMatches("", "Brand X")).toBe(false);
  });
});
```
Append to `frontend/src/api.test.ts`:
```typescript
import { renameProject, deleteProject, listDatasets, deleteDataset } from "./api";

test("renameProject PATCHes the name", async () => {
  const fake = { id: 5, name: "New", description: null, created_at: "2026-06-25T00:00:00Z" };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  const p = await renameProject(5, "New");
  expect(p.name).toBe("New");
  expect(spy).toHaveBeenCalledWith("/api/projects/5", expect.objectContaining({ method: "PATCH" }));
});

test("deleteProject DELETEs", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(null, { status: 204 }));
  await deleteProject(5);
  expect(spy).toHaveBeenCalledWith("/api/projects/5", expect.objectContaining({ method: "DELETE" }));
});

test("listDatasets GETs the datasets", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify([]), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  await listDatasets(5);
  expect(spy).toHaveBeenCalledWith("/api/projects/5/datasets");
});

test("deleteDataset DELETEs the dataset", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(null, { status: 204 }));
  await deleteDataset(5, 7);
  expect(spy).toHaveBeenCalledWith("/api/projects/5/datasets/7", expect.objectContaining({ method: "DELETE" }));
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd frontend && npx vitest run src/lib/confirmName.test.ts src/api.test.ts`
Expected: FAIL (modules/functions not found).

- [ ] **Step 3: Implement `confirmName.ts`**

`frontend/src/lib/confirmName.ts`:
```typescript
export function nameMatches(input: string, name: string): boolean {
  return input.trim() === name.trim() && input.trim() !== "";
}
```

- [ ] **Step 4: Add the client functions to `api.ts`**

In `frontend/src/api.ts`, append (near the project functions):
```typescript
export interface Dataset {
  id: number;
  filename: string;
  source_tool: string | null;
  rows_total: number;
  rows_ok: number;
  rows_skipped: number;
  status: string;
  created_at: string;
}

export async function renameProject(id: number, name: string): Promise<Project> {
  const r = await fetch(`${BASE}/projects/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name }),
  });
  if (!r.ok) throw new Error(`renameProject failed: ${r.status}`);
  return r.json();
}

export async function deleteProject(id: number): Promise<void> {
  const r = await fetch(`${BASE}/projects/${id}`, { method: "DELETE" });
  if (!r.ok) throw new Error(`deleteProject failed: ${r.status}`);
}

export async function listDatasets(projectId: number): Promise<Dataset[]> {
  const r = await fetch(`${BASE}/projects/${projectId}/datasets`);
  if (!r.ok) throw new Error(`listDatasets failed: ${r.status}`);
  return r.json();
}

export async function deleteDataset(projectId: number, datasetId: number): Promise<void> {
  const r = await fetch(`${BASE}/projects/${projectId}/datasets/${datasetId}`, { method: "DELETE" });
  if (!r.ok) throw new Error(`deleteDataset failed: ${r.status}`);
}
```

- [ ] **Step 5: Run tests + build**

Run: `cd frontend && npx vitest run src/lib/confirmName.test.ts src/api.test.ts && npm run build`
Expected: tests PASS; build clean.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/api.ts frontend/src/api.test.ts frontend/src/lib/confirmName.ts frontend/src/lib/confirmName.test.ts
git commit -m "feat(gestione): client api.ts (rename/delete project, list/delete dataset) + nameMatches"
```

---

## Task 4: Frontend — azioni ProjectSwitcher + lista dataset + wiring

**Files:**
- Modify: `frontend/src/components/layout/ProjectSwitcher.tsx`, `frontend/src/App.tsx`
- Create: `frontend/src/components/DatasetList.tsx`

**Interfaces:**
- Consumes: `renameProject`/`deleteProject`/`listDatasets`/`deleteDataset`/`Dataset` (Task 3); `nameMatches` (Task 3); `Card`/`Button`/`Input` (`components/ui`).
- Produces: `ProjectSwitcher` gains `onChanged: () => void`; `DatasetList({ projectId, reloadKey, onChanged })`.

- [ ] **Step 1: Replace `ProjectSwitcher.tsx` with the actions version**

`frontend/src/components/layout/ProjectSwitcher.tsx`:
```tsx
import { Check, ChevronsUpDown, Pencil, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { Project, createProject, deleteProject, renameProject } from "@/api";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem,
  DropdownMenuSeparator, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { nameMatches } from "@/lib/confirmName";

export function ProjectSwitcher({
  projectId, projects, onSelect, onCreated, onChanged,
}: {
  projectId: number | null;
  projects: Project[];
  onSelect: (id: number) => void;
  onCreated: (p: Project) => void;
  onChanged: () => void;
}) {
  const [name, setName] = useState("");
  const [creating, setCreating] = useState(false);
  const [editing, setEditing] = useState<number | null>(null);
  const [editVal, setEditVal] = useState("");
  const [deleting, setDeleting] = useState<number | null>(null);
  const [confirmVal, setConfirmVal] = useState("");
  const current = projects.find((p) => p.id === projectId);

  async function create() {
    if (!name.trim()) return;
    const p = await createProject(name.trim());
    setName(""); setCreating(false); onCreated(p);
  }
  async function rename(id: number) {
    if (!editVal.trim()) return;
    await renameProject(id, editVal.trim());
    setEditing(null); onChanged();
  }
  async function remove(id: number) {
    await deleteProject(id);
    setDeleting(null); setConfirmVal(""); onChanged();
  }

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="outline" className="w-full justify-between font-normal">
          <span className="truncate">{current?.name ?? "Seleziona progetto"}</span>
          <ChevronsUpDown className="ml-2 h-4 w-4 shrink-0 opacity-50" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent className="w-[260px]" align="start">
        {projects.map((p) => {
          if (editing === p.id) {
            return (
              <div key={p.id} className="flex gap-1 p-1" onKeyDown={(e) => { if (e.key === "Enter") rename(p.id); }}>
                <Input autoFocus value={editVal} onChange={(e) => setEditVal(e.target.value)} className="h-8" />
                <Button size="sm" className="h-8" onClick={() => rename(p.id)}>OK</Button>
                <Button size="sm" variant="outline" className="h-8" onClick={() => setEditing(null)}>×</Button>
              </div>
            );
          }
          if (deleting === p.id) {
            return (
              <div key={p.id} className="space-y-1 p-1">
                <p className="text-xs text-muted-foreground">Digita «{p.name}» per confermare</p>
                <div className="flex gap-1">
                  <Input autoFocus value={confirmVal} onChange={(e) => setConfirmVal(e.target.value)} className="h-8" placeholder={p.name} />
                  <Button size="sm" variant="destructive" className="h-8" disabled={!nameMatches(confirmVal, p.name)} onClick={() => remove(p.id)}>Elimina</Button>
                  <Button size="sm" variant="outline" className="h-8" onClick={() => { setDeleting(null); setConfirmVal(""); }}>×</Button>
                </div>
              </div>
            );
          }
          return (
            <DropdownMenuItem key={p.id} onSelect={() => onSelect(p.id)} className="group">
              <Check className={`mr-2 h-4 w-4 ${p.id === projectId ? "opacity-100" : "opacity-0"}`} />
              <span className="truncate">{p.name}</span>
              <span className="ml-auto flex items-center gap-1 opacity-0 group-hover:opacity-100">
                <button aria-label="Rinomina" onClick={(e) => { e.preventDefault(); e.stopPropagation(); setEditing(p.id); setEditVal(p.name); }}
                  className="text-muted-foreground hover:text-foreground"><Pencil className="h-3.5 w-3.5" /></button>
                <button aria-label="Elimina" onClick={(e) => { e.preventDefault(); e.stopPropagation(); setDeleting(p.id); setConfirmVal(""); }}
                  className="text-muted-foreground hover:text-destructive"><Trash2 className="h-3.5 w-3.5" /></button>
              </span>
            </DropdownMenuItem>
          );
        })}
        {projects.length > 0 && <DropdownMenuSeparator />}
        {creating ? (
          <div className="flex gap-1 p-1" onKeyDown={(e) => { if (e.key === "Enter") create(); }}>
            <Input autoFocus value={name} onChange={(e) => setName(e.target.value)} placeholder="Nome progetto" className="h-8" />
            <Button size="sm" className="h-8" onClick={create}>OK</Button>
          </div>
        ) : (
          <DropdownMenuItem onSelect={(e) => { e.preventDefault(); setCreating(true); }}>
            <Plus className="mr-2 h-4 w-4" /> Nuovo progetto
          </DropdownMenuItem>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
```

- [ ] **Step 2: Create `DatasetList.tsx`**

`frontend/src/components/DatasetList.tsx`:
```tsx
import { Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { Dataset, deleteDataset, listDatasets } from "@/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export function DatasetList({ projectId, reloadKey, onChanged }: { projectId: number; reloadKey: number; onChanged: () => void }) {
  const [datasets, setDatasets] = useState<Dataset[] | null>(null);
  const [confirming, setConfirming] = useState<number | null>(null);

  useEffect(() => { listDatasets(projectId).then(setDatasets).catch(() => setDatasets([])); }, [projectId, reloadKey]);

  async function remove(id: number) {
    await deleteDataset(projectId, id);
    setConfirming(null);
    onChanged();
  }

  if (!datasets) return null;
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Dataset caricati</CardTitle></CardHeader>
      <CardContent>
        {datasets.length === 0 && <p className="text-sm text-muted-foreground">nessun dataset caricato</p>}
        <ul className="space-y-1.5 text-sm">
          {datasets.map((d) => (
            <li key={d.id} className="flex items-center gap-2">
              <span className="truncate">{d.filename}</span>
              <span className="shrink-0 text-xs text-muted-foreground">
                {d.rows_ok}/{d.rows_total} righe · {new Date(d.created_at).toLocaleDateString("it-IT")}
              </span>
              <span className="ml-auto flex shrink-0 items-center gap-1">
                {confirming === d.id ? (
                  <>
                    <span className="text-xs text-muted-foreground">Confermi?</span>
                    <Button size="sm" variant="destructive" className="h-7" onClick={() => remove(d.id)}>Elimina</Button>
                    <Button size="sm" variant="outline" className="h-7" onClick={() => setConfirming(null)}>Annulla</Button>
                  </>
                ) : (
                  <button aria-label="Elimina dataset" onClick={() => setConfirming(d.id)}
                    className="text-muted-foreground hover:text-destructive"><Trash2 className="h-4 w-4" /></button>
                )}
              </span>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}
```

- [ ] **Step 3: Wire `App.tsx`**

In `frontend/src/App.tsx`:
1. Add the import:
```typescript
import { DatasetList } from "@/components/DatasetList";
```
2. Change `refreshProjects` to reconcile a deleted current project:
```typescript
  async function refreshProjects() {
    const list = await listProjects();
    setProjects(list);
    setProjectId((cur) => (cur != null && !list.some((p) => p.id === cur) ? null : cur));
  }
```
3. Pass `onChanged` to the `Sidebar` so it reaches `ProjectSwitcher`. The `Sidebar` is rendered with the switcher props; add `onChanged={refreshProjects}` to the `Sidebar` invocation, and thread it through `Sidebar` to `ProjectSwitcher` (Sidebar passes `projectId/projects/onSelectProject/onCreated` to ProjectSwitcher — add `onChanged`).
   - In `App.tsx`, the `<Sidebar ... />` gains `onChanged={refreshProjects}`.
   - In `frontend/src/components/layout/Sidebar.tsx`, add `onChanged: () => void;` to the props type and pass `onChanged={onChanged}` to `<ProjectSwitcher ... />`.
4. In the `dati` branch, render `DatasetList` between `UploadPanel` and `MentionsTable`:
```tsx
            <div className="space-y-4">
              <UploadPanel projectId={projectId} onPreview={setPreview} />
              <DatasetList projectId={projectId} reloadKey={reloadKey} onChanged={() => setReloadKey((k) => k + 1)} />
              <MentionsTable projectId={projectId} reloadKey={reloadKey} />
            </div>
```

- [ ] **Step 4: Typecheck + build + full frontend tests**

Run: `cd frontend && npx tsc --noEmit && npm test && npm run build`
Expected: no TS errors; all vitest pass; build clean.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/layout/ProjectSwitcher.tsx frontend/src/components/layout/Sidebar.tsx frontend/src/components/DatasetList.tsx frontend/src/App.tsx
git commit -m "feat(gestione): azioni rinomina/elimina nel ProjectSwitcher + lista dataset nel tab Dati"
```

---

## Task 5 (verifica): full-suite + build

**Files:** nessuno.

- [ ] **Step 1: Backend full suite** — Run: `cd backend && .venv/bin/python -m pytest -q` → all green.
- [ ] **Step 2: Frontend tests + build** — Run: `cd frontend && npm test && npm run build` → all pass; build clean.

---

## Task 6 (verifica e2e, manuale)

**Files:** nessuno.

- [ ] **Step 1:** Ricostruisci il backend di verifica (nessuna migrazione, ma serve il nuovo codice): `docker compose -f docker-compose.yml -f docker-compose.verify.yml up -d --build backend`.
- [ ] **Step 2:** Browser (frontend :5199): apri lo switcher → su un progetto-artefatto di test (es. `M4 E2E`) usa 🗑️ → digita il nome → **Elimina** → sparisce dalla lista. Se era il corrente, l'app torna all'empty-state. Prova anche ✏️ rinomina su un progetto.
- [ ] **Step 3:** Seleziona un progetto con dati → tab **Dati** → lista **"Dataset caricati"**: elimina un dataset → conferma → la lista mention si aggiorna. Screenshot.

---

## Self-Review (compilata)

**Spec coverage:**
- §2 PATCH rinomina + DELETE progetto + cascade → Task 1. ✓
- §2 GET datasets + DELETE dataset + cascade → Task 2. ✓
- §2 schemi ProjectUpdate/DatasetOut → Task 1/2. ✓
- §3 ProjectSwitcher azioni (rinomina + elimina type-the-name) → Task 4. ✓
- §3 DatasetList nel tab Dati + refresh mention → Task 4. ✓
- §3 api.ts 4 funzioni + reset progetto corrente → Task 3 + Task 4. ✓
- §4 testing (cascade progetto/dataset, 404, list, nameMatches, api) → Task 1/2/3 + Task 5/6. ✓

**Placeholder scan:** nessun TBD/TODO; codice/comandi concreti. ✓

**Type consistency:** `delete_project_cascade(db, project_id)`/`delete_dataset_cascade(db, dataset_id)` (Task 1/2); `Dataset`/`renameProject`/`deleteProject`/`listDatasets`/`deleteDataset` (Task 3) consumati da DatasetList/ProjectSwitcher (Task 4); `nameMatches(input, name)` (Task 3) usato nel ProjectSwitcher (Task 4); `onChanged` aggiunto a ProjectSwitcher (Task 4) ↔ Sidebar ↔ App refreshProjects. `ProjectUpdate {name}` ↔ renameProject(id, name). ✓

**Nota Sidebar:** il `ProjectSwitcher` è reso dentro `Sidebar.tsx` — Task 4 Step 3 aggiunge `onChanged` ai props di `Sidebar` e lo inoltra. Verificare la firma reale di `Sidebar` props durante l'implementazione (potrebbe già avere un blocco props dove inserirlo).

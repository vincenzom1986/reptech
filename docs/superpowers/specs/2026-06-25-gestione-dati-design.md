# Gestione dati — eliminazione/rinomina progetti e dataset

**Data:** 2026-06-25
**Branch previsto:** `gestione-dati` (off `main` @ `e43717b`)
**Stato:** design approvato in brainstorm, in attesa di review utente → piano

## 1. Obiettivo e scope

Colmare il gap CRUD più evidente: oggi esistono solo *crea progetto* e *lista*, **nessuna eliminazione/rinomina**. Si accumulano progetti e dataset per sempre (lo switcher è pieno di artefatti di test non cancellabili). Questa onda aggiunge l'igiene dei dati: rinominare/eliminare progetti, elencare/eliminare i dataset caricati.

**In scope:**
- Rinomina progetto.
- Elimina progetto (cascade su tutte le tabelle figlie).
- Lista dataset di un progetto (nuova vista, oggi assente in UI).
- Elimina singolo dataset (cascade le sue mention).

**Fuori scope:** soft delete/archivio (scelto **hard delete**); eliminazione a livello di singola mention (granularità non utile); auth/permessi (è M5).

**Decisioni (brainstorm):** scope completo progetto+dataset; **hard delete** (righe rimosse davvero) con **conferma** (per il progetto, digitando il nome).

## 2. Backend

Quattro endpoint in `app/api/projects.py` (risorsa "progetto"):
- `PATCH /projects/{id}` — rinomina. Body `ProjectUpdate {name: str}` (solo il nome; la `description` non è editata in questa onda → nessun rischio di azzerarla per omissione) → `ProjectOut`. 404 se assente.
- `DELETE /projects/{id}` → **204 No Content**. Cascade.
- `GET /projects/{id}/datasets` → `list[DatasetOut]` (`id, filename, source_tool, rows_total, rows_ok, rows_skipped, status, created_at`), ordinati per `id` desc.
- `DELETE /projects/{id}/datasets/{dataset_id}` → **204**. Cascade le mention del dataset. 404 se il dataset non esiste o non appartiene al progetto.

**Cascade espliciti, in transazione** (il DB non ha cascade FK: tutte le FK sono semplici → bulk delete in ordine sicuro, un solo commit, rollback su errore):
- `delete_project_cascade(db, project_id)` (helper puro): elimina in quest'ordine — `Mention` (per `project_id`) **prima** (le mention hanno FK anche verso `datasets`), poi `Dataset`, `IndexConfig`, `AiInsight`, `ProjectThemes` (per `project_id`), infine la `Project`. Usa `db.query(Model).filter(Model.project_id == project_id).delete(synchronize_session=False)`.
- `delete_dataset_cascade(db, dataset_id)`: elimina `Mention` (per `dataset_id`) poi la `Dataset`.

**Schemi:** nuovo `ProjectUpdate` e `DatasetOut` in `app/schemas/`. `_require_project` (riuso da `app.api.analytics`) per il 404. Nessuna migrazione (operazioni su tabelle esistenti).

## 3. Frontend / UX

- **`ProjectSwitcher`** (`components/layout/`): ogni riga progetto guadagna due azioni in coda — ✏️ **rinomina** (la riga diventa un input + OK/Annulla) e 🗑️ **elimina** (mostra inline "Digita «nome» per confermare" con input; bottone *Elimina* abilitato solo se il testo combacia esattamente col nome, + *Annulla*). Su elimina riuscita: se è il progetto corrente, la selezione viene azzerata; lista ricaricata. Nuova prop `onChanged: () => void` (App ricarica i progetti). Helper puro per il match nome→abilita-conferma.
- **Tab Dati:** nuovo componente **`DatasetList`** ("Dataset caricati") sopra la `MentionsTable`: una riga per dataset (filename · righe ok/totali · data · stato come chip) con 🗑️ → conferma inline a due bottoni (*Elimina*/*Annulla*) → `deleteDataset` → refresh dataset **e** mention (incrementa il `reloadKey` esistente). Empty-state "nessun dataset caricato".
- **`api.ts`:** interfaccia `Dataset` + `renameProject(id, name) -> Promise<Project>`, `deleteProject(id) -> Promise<void>`, `listDatasets(projectId) -> Promise<Dataset[]>`, `deleteDataset(projectId, datasetId) -> Promise<void>`.
- **`App.tsx`:** se viene eliminato il progetto corrente → `setProjectId(null)` (torna all'empty-state); ricarica `projects`. Passa `onChanged` allo switcher.
- Nessuna nuova dipendenza; conferma **inline** (nessun nuovo primitivo dialog — non esiste in `components/ui/`).

## 4. Testing

- **Backend pytest** (cuore):
  - *Elimina progetto cascade:* seed progetto A con 1 mention + 1 dataset + 1 index_config + 1 ai_insight + 1 project_themes **e** un progetto B con i suoi dati → `DELETE /projects/A` → 204; tutte e 5 le tabelle figlie vuote per A; **B e i suoi dati intatti** (no over-delete).
  - *Rinomina:* `PATCH /projects/{id}` con nuovo nome → 200, nome aggiornato; 404 su id inesistente.
  - *Elimina dataset cascade:* 2 dataset (D1, D2) ciascuno con mention → `DELETE .../datasets/D1` → 204; le mention di D1 sparite, **D2 + le sue mention intatti**, riga D1 sparita; 404 se il dataset non è del progetto.
  - *Lista dataset:* `GET .../datasets` ritorna i dataset del progetto.
- **Frontend vitest/build**: `api.test.ts` per le 4 funzioni (URL + metodo: PATCH/DELETE/GET); helper puro del match nome-conferma testato; `DatasetList`/`ProjectSwitcher` verificati via `npm run build`.
- **e2e Playwright** (manuale): dallo switcher elimino un progetto-artefatto di test (digitando il nome) → sparisce dalla lista; nel tab Dati elimino un dataset → la lista mention si aggiorna.

## 5. Note di metodo / rischi

- **Irreversibilità:** hard delete; mitigato dalla conferma (type-the-name per il progetto, che può cancellare anche decine di migliaia di mention). Nessun annullamento.
- **Ordine del cascade:** `Mention` va eliminata prima di `Dataset` (FK `mention.dataset_id → datasets.id`). Le altre figlie (`index_config`/`ai_insight`/`project_themes`) FK solo a `projects` → ordine fra loro irrilevante, purché prima della `Project`.
- **Atomicità:** un solo `db.commit()` a fine cascade; se un delete fallisce, `rollback` lascia tutto coerente (nessuno stato parziale).
- **Concorrenza:** non gestita (tool interno mono-utente); due delete simultanei dello stesso progetto darebbero un 404 al secondo — accettabile.
- **`synchronize_session=False`** sui bulk delete: corretto perché non si riusa la sessione dopo (commit immediato); evita il caricamento delle righe in memoria (scala sui 57k).

## 6. Riuso esistente (riepilogo)

- `_require_project` (`app.api.analytics`) → 404.
- `ProjectOut`/`ProjectCreate` (`app.schemas.project`) → schema rinomina.
- modelli `Mention`/`Dataset`/`IndexConfig`/`AiInsight`/`ProjectThemes`/`Project` → cascade.
- `ProjectSwitcher` (selezione), `MentionsTable`, Card/Button/Input → UI.
- `reloadKey` esistente in `App.tsx` → refresh mention dopo delete dataset.

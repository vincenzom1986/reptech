# Tooltip arricchito grafo temi — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Nel tooltip dei nodi del grafo "Rete dei temi", oltre a volume/reach, mostrare formati (foto/video/…) e mix tipo-post (originali/ricondivisioni/reply).

**Architecture:** Backend: estendi i nodi della funzione PURA `theme_network` con `media`/`post_types` (calcolati dai theme rows, che già contengono `media_type`/`post_type`). Frontend: due righe in più nel tooltip. Nessun nuovo endpoint/LLM/fetch/dep.

**Tech Stack:** FastAPI (pure Python), React+TS.

## Global Constraints
- `theme_network` resta PURA/deterministica (in `themes.py`). Nessun cambio SQL → smoke Postgres NON necessario.
- Riusa `insights.normalize_media_type` (backend) e `lib/postTypeLabel` (frontend). Nessuna nuova chiamata LLM.
- Frontend: NIENTE component-test (no jsdom) → verifica = `npx vitest run` (esistenti verdi) + `npm run build`.
- Campi additivi → i test endpoint esistenti (`test_theme_network.py`) restano verdi.
- Backend: `cd backend && .venv/bin/python -m pytest`. Frontend: `cd frontend && npx vitest run && npm run build`. `.venv/bin/python`.
- Trailer ESATTO: `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

## File Structure
- `backend/app/metrics/themes.py` — nodi `theme_network` + `media`/`post_types`.
- `backend/tests/test_theme_network.py` — test dei nuovi campi.
- `frontend/src/api.ts` — `ThemeNetworkNode` + `media`/`post_types`.
- `frontend/src/components/themes/ThemeNetwork.tsx` — 2 righe nel tooltip.

---

### Task 1: Backend — `media`/`post_types` nei nodi di `theme_network`

**Files:**
- Modify: `backend/app/metrics/themes.py`
- Test: `backend/tests/test_theme_network.py` (aggiungi un test)

**Interfaces:**
- Produces: nodi di `theme_network` con `"media": [{"label","count"}]` (top-3, count desc) e `"post_types": [{"type","count"}]` (top-3, count desc), oltre ai campi esistenti.

- [ ] **Step 1: Aggiungi il test** — in `backend/tests/test_theme_network.py` aggiungi (riusa `_TAX` già definito nel file):
```python
def test_theme_network_node_media_and_post_types():
    rows = [
        {"text": "prezzo caro", "sentiment": 0.0, "reach": 0, "media_type": "PHOTO", "post_type": "post"},
        {"text": "prezzo caro", "sentiment": 0.0, "reach": 0, "media_type": "VIDEO,LINK", "post_type": "repost"},
        {"text": "prezzo caro", "sentiment": 0.0, "reach": 0, "media_type": "PHOTO", "post_type": "post"},
    ]
    net = theme_network(rows, _TAX, {t["id"]: t["name"] for t in _TAX})
    prezzi = next(n for n in net["nodes"] if n["id"] == "prezzi")
    assert {m["label"]: m["count"] for m in prezzi["media"]} == {"Foto": 2, "Misto": 1}
    assert prezzi["media"][0]["label"] == "Foto"  # ordinato per count desc
    assert {p["type"]: p["count"] for p in prezzi["post_types"]} == {"post": 2, "repost": 1}
    assert prezzi["post_types"][0]["type"] == "post"


def test_theme_network_media_post_types_defaults():
    rows = [{"text": "prezzo caro", "sentiment": 0.0, "reach": 0, "media_type": None, "post_type": ""}]
    net = theme_network(rows, _TAX, {t["id"]: t["name"] for t in _TAX})
    prezzi = next(n for n in net["nodes"] if n["id"] == "prezzi")
    assert prezzi["media"] == [{"label": "(sconosciuto)", "count": 1}]
    assert prezzi["post_types"] == [{"type": "unknown", "count": 1}]
```

- [ ] **Step 2: esegui → falliscono (nodi senza `media`/`post_types`)**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_theme_network.py -q`
Expected: FAIL (KeyError `media`/`post_types`).

- [ ] **Step 3: estendi `theme_network` in `themes.py`** — cambia l'import da insights e il dict del nodo. Import:
```python
from app.metrics.insights import week_start, normalize_media_type
```
Nel loop `for t in taxonomy:` (dove si costruisce `nodes.append({...})`), prima dell'append calcola i due Counter e aggiungi i due campi:
```python
        media_c = Counter(normalize_media_type(r.get("media_type")) for r in trows)
        pt_c = Counter((r.get("post_type") or "").strip() or "unknown" for r in trows)
        nodes.append({
            "id": tid,
            "name": name_by_id.get(tid, tid),
            "volume": len(trows),
            "reach": round(sum(_num(r.get("reach")) for r in trows)),
            "sentiment_score": round(sum(sents) / len(sents), 3) if sents else None,
            "media": [{"label": k, "count": v} for k, v in media_c.most_common(3)],
            "post_types": [{"type": k, "count": v} for k, v in pt_c.most_common(3)],
        })
```
(`Counter` è già importato in `themes.py`.)

- [ ] **Step 4: esegui i test → passano**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_theme_network.py -q`
Expected: PASS (i test esistenti + i 2 nuovi).

- [ ] **Step 5: suite intera (SQLite) verde**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest -q`
Expected: PASS (i campi additivi non rompono gli altri test).

- [ ] **Step 6: Commit**
```bash
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight
git add backend/app/metrics/themes.py backend/tests/test_theme_network.py
git commit -m "$(printf 'feat(themes): media e post_types nei nodi di theme_network (per il tooltip)\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

### Task 2: Frontend — tipi + 2 righe nel tooltip

**Files:**
- Modify: `frontend/src/api.ts`
- Modify: `frontend/src/components/themes/ThemeNetwork.tsx`

**Interfaces:**
- Consumes: nodi con `media`/`post_types` (Task 1); `postTypeLabel` (`@/lib/postTypeLabel`).

- [ ] **Step 1: `api.ts` — estendi `ThemeNetworkNode`** — sostituisci la riga dell'interfaccia con:
```ts
export interface ThemeNetworkNode { id: string; name: string; volume: number; reach: number; sentiment_score: number | null; media: { label: string; count: number }[]; post_types: { type: string; count: number }[] }
```

- [ ] **Step 2: `ThemeNetwork.tsx` — import + 2 righe nel tooltip** — aggiungi in testa `import { postTypeLabel } from "@/lib/postTypeLabel";`. Nel blocco tooltip, subito DOPO la riga `<div className="text-muted-foreground">Temi connessi: {layout.degree[n.id] || 0}</div>`, aggiungi:
```tsx
                    {n.media?.length > 0 && (
                      <div className="text-muted-foreground">Formati: {n.media.slice(0, 3).map((m: any) => `${m.label} ${Math.round((m.count / n.volume) * 100)}%`).join(" · ")}</div>
                    )}
                    {n.post_types?.length > 0 && (
                      <div className="text-muted-foreground">Tipi: {n.post_types.slice(0, 3).map((p: any) => `${postTypeLabel(p.type)} ${Math.round((p.count / n.volume) * 100)}%`).join(" · ")}</div>
                    )}
```
(`n` è tipizzato `any` nel tooltip, quindi `n.media`/`n.post_types` compilano; il tipo `ThemeNetworkNode` aggiornato serve per `d.nodes`.)

- [ ] **Step 3: vitest + build**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/frontend && npx vitest run && npm run build`
Expected: test esistenti verdi + build OK (tsc: `ThemeNetworkNode` coerente, `postTypeLabel` risolto).

- [ ] **Step 4: Commit**
```bash
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight
git add frontend/src/api.ts frontend/src/components/themes/ThemeNetwork.tsx
git commit -m "$(printf 'feat(themes): tooltip grafo con formati e tipi di post per tema\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

## Self-Review (compilata)
**Spec coverage:** `media`/`post_types` nei nodi (+test) → Task 1; tipi + 2 righe tooltip (label via postTypeLabel, % su volume) → Task 2. Fuori scope (sottotemi/endpoint/LLM) NON in alcun task ✓.

**Placeholder scan:** codice completo per backend (import+dict nodo+2 test) e frontend (tipo+tooltip). Nessun "TBD".

**Type consistency:** nodo `{…, media:[{label,count}], post_types:[{type,count}]}` (backend) ↔ `ThemeNetworkNode` (api.ts) ↔ uso `n.media`/`n.post_types` nel tooltip; `postTypeLabel(type)` mappa gli id.

**Rischi:** (a) `most_common(3)` su tie → ordine di inserimento (deterministico per il test coi conteggi distinti). (b) `post_type` vuoto/None → "unknown" (coerente con `conversation_types`). (c) media `(sconosciuto)`/post `unknown` mostrati come tali (label "Altro" per unknown via postTypeLabel; "(sconosciuto)" per media resta così). (d) % su `n.volume` (>0 sempre).

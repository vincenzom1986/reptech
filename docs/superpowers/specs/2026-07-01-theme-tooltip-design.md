# Tooltip arricchito del grafo temi — Design

**Data:** 2026-07-01
**Branch:** `theme-tooltip` (off `main` @ 3924c70)

## Goal
Arricchire il tooltip on-hover dei nodi del grafo "Rete dei temi": oltre a volume/reach, mostrare i **formati** dominanti (foto/video/…) e il **mix tipo-post** (originali / ricondivisioni / reply) del tema — per capire a colpo d'occhio "che formati usano gli utenti in quel cluster".

## Contesto (stato attuale)
- `themes.theme_network(rows, taxonomy, name_by_id, min_weight=1)` (pura): costruisce i nodi da `by_theme[tid]` (righe del tema). Le righe (da `_fetch_rows`) contengono GIÀ `media_type` e `post_type`.
- `insights.normalize_media_type(raw)` → categorie pulite (Foto/Video/Carosello/Link/GIF/Misto/(sconosciuto)). `themes.py` importa già `week_start` da insights.
- `post_type` valori: `post`/`repost`/`reply`/`news`/`unknown`; label via frontend `lib/postTypeLabel.ts` (post→"Post originale", repost→"Repost/share", reply→"Reply/commento", news→"News/articolo", unknown→"Altro"). `conversation_types` normalizza `post_type` vuoto→"unknown" (`nullif(...,"")`).
- Frontend `components/themes/ThemeNetwork.tsx`: nodo `ThemeNetworkNode {id,name,volume,reach,sentiment_score}`; tooltip on-hover mostra nome/volume/reach/temi-connessi.

## Decisioni (brainstorming)
1. **Decomposizione**: solo il tooltip arricchito ora; i **sottotemi** in un'ondata successiva (approccio **no-LLM / no-costi** come richiesto dall'utente — es. keyword-satellite o top-termini derivati, da decidere lì).
2. Nessun nuovo endpoint/fetch/LLM: tutto calcolato nei nodi di `theme_network` dai dati già presenti.

---

## Componenti

### 1. Backend — estendi i nodi di `theme_network` (`backend/app/metrics/themes.py`)
- Import: aggiungi `normalize_media_type` all'import `from app.metrics.insights import week_start` → `from app.metrics.insights import week_start, normalize_media_type`. (`Counter` già in uso.)
- Nel loop di costruzione nodi, per ogni tema calcola dai suoi `trows`:
  - `media` = **top-3** categorie: `Counter(normalize_media_type(r.get("media_type")) for r in trows).most_common(3)` → `[{"label": k, "count": v}, ...]`.
  - `post_types` = **top-3** tipi: normalizza `pt = (r.get("post_type") or "").strip() or "unknown"`; `Counter(...).most_common(3)` → `[{"type": k, "count": v}, ...]`.
- Aggiungi `"media"` e `"post_types"` al dict del nodo (accanto a volume/reach/sentiment_score). `count` è int; l'ordine è per count desc (most_common).

### 2. Frontend — tipi (`frontend/src/api.ts`)
- `ThemeNetworkNode` guadagna: `media: { label: string; count: number }[]` e `post_types: { type: string; count: number }[]`.

### 3. Frontend — tooltip (`frontend/src/components/themes/ThemeNetwork.tsx`)
- Nel tooltip on-hover, sotto "Temi connessi", aggiungi 2 righe leggere (solo se l'array non è vuoto), calcolando la % sul `volume` del nodo:
  - **Formati**: es. `Foto 60% · Video 30%` — `media.map(m => \`${labelMedia} ${Math.round(m.count/volume*100)}%\`)` (label = `m.label`, già normalizzato IT).
  - **Tipi**: es. `Post originale 70% · Repost/share 25%` — usa `postTypeLabel(pt.type)` (import da `@/lib/postTypeLabel`).
- Mostra al massimo i primi 2-3 elementi già limitati dal backend; mantieni il tooltip conciso.

## Data flow
Invariato: `GET /analytics/theme-network` → `theme_network` (ora nodi con `media`/`post_types`) → `ThemeNetwork` tooltip.

## Error handling / edge cases
- Tema con `media_type`/`post_type` tutti nulli → `normalize_media_type(None)="(sconosciuto)"` e `post_type→"unknown"` → gli array contengono quelle categorie; il frontend le mostra (label "Altro" per unknown). Nessun crash; % su volume>0 (i nodi hanno sempre volume>0).
- Array vuoto (impossibile per un nodo con volume>0, ma difensivo) → riga omessa.

## Testing
- Backend: estendi/duplica un test di `theme_network` — seed con mention che hanno `media_type` (es. "PHOTO", "VIDEO,LINK") e `post_type` (es. "post", "repost") in un tema; asserisci che il nodo abbia `media` e `post_types` con i conteggi/ordine attesi (es. Foto count corretto, "Misto" per PHOTO,LINK; post_types post/repost coi conteggi). Pura, nessun LLM/DB nuovo. (L'endpoint non cambia contratto oltre ai due campi additivi → i test endpoint esistenti restano verdi.)
- Frontend: NIENTE component-test (no jsdom). La logica è presentazione (label+%); coperta da `npm run build` + smoke live. (`postTypeLabel` ha già il suo test.)
- Smoke Postgres non necessario (nessun cambto SQL; `theme_network` è puro su rows già fetchate). Suite backend verde.

## Scope
**In:** `media`/`post_types` nei nodi di `theme_network`; tipi frontend; 2 righe nel tooltip di `ThemeNetwork`.
**Fuori:** sottotemi (ondata successiva, no-LLM); nuovi endpoint; grafici; cambi al layout del grafo.

## Open questions
Nessuna (risolte in brainstorming).

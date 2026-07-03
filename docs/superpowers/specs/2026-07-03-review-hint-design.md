# Guida contestuale "da rivedere" + alias "Page Type"→canale — Design

**Data:** 2026-07-03
**Branch:** `review-hint` (off `main` @6d82127)
**Tipo:** micro-ondata (no LLM / no migrazione / no dipendenze). Due pezzi: (0) backend alias mapping; (1-2) frontend hint.

## Causa reale (dal file dell'utente)
Il file che ha scatenato "da rivedere" è una **Brandwatch "Mention Data Export"** (header Title Case — Date, Snippet, Full Text, Sentiment, Author, **Page Type**… — con 8 righe di preambolo sopra l'header: "Mention Data Export", "Project Id", "Start Date"…). Girando l'euristica reale (`_heuristic_match`) sulle sue colonne, **4 dei 5 campi chiave si auto-mappano** (Date→published_at, Snippet/Full Text→text, Sentiment→sentiment, Author→author_handle); **manca solo `channel`**, perché la colonna **"Page Type"** (che in Brandwatch È la piattaforma: facebook/twitter/instagram) non è tra gli alias di `channel` in [mapping.py:28](../../../backend/app/ingest/mapping.py#L28). Quindi il file va in `⚠ da rivedere` per un solo campo non riconosciuto.
→ La guida cura il **sintomo**; l'alias cura la **causa**. Facciamo entrambi.

## Problema (UX)
Nel wizard di mappatura (dopo l'upload di un file), ogni file mostra un chip di stato:
`✓ pronto` / `⚠ da rivedere` / `saltato` ([FileMappingCard.tsx:25-30](../../../frontend/src/components/ingest/FileMappingCard.tsx#L25-L30)).
Lo stato `review` scatta quando **manca ≥1 dei 5 campi chiave** (`RECOMMENDED_FIELDS` in [lib/coverage.ts](../../../frontend/src/lib/coverage.ts): data, testo, canale, autore, sentiment).
Oggi il chip `⚠ da rivedere` è "nudo": non spiega **perché** appare né **cosa fare**. La card ha in fondo la riga "Campi chiave: canale ✗ …" (riepilogo a colpo d'occhio), ma nessuna istruzione azionabile. Un utente nuovo non sa che deve mappare i campi mancanti (o importare comunque).

## Obiettivo
Quando un file è `⚠ da rivedere`, mostrare — **al momento in cui appare**, sempre visibile (non a hover) — una riga guida che **nomina i campi chiave mancanti** e dice l'azione.

## Decisioni (brainstorming)
1. **Scope = alias + hint** (scelto dall'utente): sistemare la causa (auto-map di "Page Type") E aggiungere la guida come fallback.
2. **Forma hint:** per-file dinamico (non banner-legenda, non entrambi), **sempre visibile** (non tooltip a hover: l'utente nuovo deve vederlo subito).
3. **Copy azionabile** con singolare/plurale, che nomina i campi mancanti:
   - 1 mancante → «Manca **1 campo chiave: canale**. Assegnalo nella colonna "Campo canonico" qui sotto, oppure importa comunque se è voluto.»
   - N mancanti → «Mancano **2 campi chiave: canale, sentiment**. Assegnali nella colonna "Campo canonico" qui sotto, oppure importa comunque se è voluto.»
4. **Hint solo per lo stato `review`.** `✓ pronto` e `saltato` invariati (i file `saltato` mostrano già i propri `warnings`). YAGNI: niente legenda, niente tooltip, niente stato skip.
5. La riga "Campi chiave: … ✗" in fondo **resta** (riepilogo); la nuova riga in alto è l'istruzione.
6. **Alias:** aggiungere `"page type"` alla riga `channel`. Verificato che non introduce falsi positivi fuzzy (vicini più vicini ben sotto la soglia 88: "Message Type" 76,2, "Post Type" 66,7, "Media Type" 63,2) → sicuro.

## Componenti

### 0. Backend — alias "Page Type" → `channel` (`app/ingest/mapping.py`)
Aggiungere `"page type"` all'insieme di alias di `channel` (riga 28):
```python
"channel": {"channel", "canale", "platform", "piattaforma", "source", "network", "social network", "media provider", "page type"},
```
Dopo `_match_normalize` (camelCase-split + lowercase + punteggiatura→spazio), l'alias `"page type"` copre "Page Type", "PageType", "page_type", "page-type" (match esatto), e "pagetype" via fuzzy (~94 ≥ 88). Il match esatto (`nh in aliases`) ritorna `channel` con confidence 1.0 prima di qualsiasi fuzzy. **Nessun'altra modifica** al mapper.

### 1. Helper puro — `frontend/src/lib/coverage.ts`
Nuova funzione pura (testabile via vitest, come gli altri helper):
```ts
export function reviewHintText(missingLabels: string[]): string {
  const n = missingLabels.length;
  const list = missingLabels.join(", ");
  if (n === 1) {
    return `Manca 1 campo chiave: ${list}. Assegnalo nella colonna "Campo canonico" qui sotto, oppure importa comunque se è voluto.`;
  }
  return `Mancano ${n} campi chiave: ${list}. Assegnali nella colonna "Campo canonico" qui sotto, oppure importa comunque se è voluto.`;
}
```
- Input = label dei campi chiave non coperti (es. `["canale", "sentiment"]`), nell'ordine di `RECOMMENDED_FIELDS`.
- Non gestisce il caso `n === 0` (non viene mai chiamata a copertura piena; la card la invoca solo in stato `review`, dove `missing ≥ 1`).

### 2. Rendering — `frontend/src/components/ingest/FileMappingCard.tsx`
`coverage` e `missing` sono già calcolati nella card. In cima a `CardContent`, **solo quando `status === "review"`**, renderizzare una riga ambra sempre visibile:
```tsx
{status === "review" && (
  <p className="mb-2 flex items-start gap-1.5 rounded-md border border-amber-500/30 bg-amber-500/10 p-2 text-xs text-amber-700">
    <span aria-hidden>⚠</span>
    <span>{reviewHintText(coverage.filter((c) => !c.covered).map((c) => c.label))}</span>
  </p>
)}
```
Posizionata **prima** dei `warnings` e della tabella. Nessun altro cambiamento alla card.

## Data flow
`fieldCoverage(mapping)` (già presente) → `coverage.filter(!covered).map(label)` → `reviewHintText(labels)` → stringa mostrata. Tutto sincrono, nessuna fetch, nessuno stato nuovo.

## Edge cases
- Copertura piena → `status !== "review"` → hint non renderizzato (helper mai chiamato con lista vuota).
- File `saltato` (`will_skip`) → `status === "skip"` → nessun hint (invariato).
- Man mano che l'utente mappa i campi dai menu, `missing` scende: a 0 il chip diventa `✓ pronto` e l'hint sparisce (reattivo, già garantito dallo stato `maps` in `MappingReview`).

## Testing
- **pytest (backend)** su `_heuristic_match` / `propose_mapping`: "Page Type" → `channel` (conf 1.0); + guardia anti-regressione che una colonna vicina ("Post Type" o "Media Type") NON mappi a `channel` (resta `None` o il suo campo). Riuso dei test di mapping esistenti come modello.
- **vitest (puro)** su `reviewHintText`: caso 1-mancante (singolare, nome corretto) e N-mancanti (plurale, conteggio + elenco nell'ordine). Non tautologico.
- `npm run build` (tsc) come gate di tipo. **Nessun component-test** (frontend senza jsdom/testing-library).
- **Smoke live** (upload reale del file Brandwatch dell'utente): (a) il file ora auto-mappa il canale da "Page Type" → chip `✓ pronto` senza intervento; (b) verifico che le 8 righe di preambolo vengano saltate dall'extract (colonne corrette nel wizard); (c) forzando l'unmap di un campo chiave, l'hint appare nominandolo e sparisce rimappando.

## Scope
**In:** alias `"page type"`→`channel` in mapping.py (+ test) · helper puro `reviewHintText` · riga guida in `FileMappingCard` per lo stato `review`.
**Fuori:** legenda/tooltip, guida per lo stato `saltato`, altri alias/formati, gestione preambolo (solo verifica in smoke, non modifica).

## Open questions
Nessuna (forma, visibilità, copy, scope decisi in brainstorming).

# Geo + Demografia — Design

**Data:** 2026-07-01
**Branch:** `geo-demografia` (off `main` @ 4d1e555)

## Goal
Due pannelli Dashboard — **Geo** (paese) e **Demografia** (genere) — dalle colonne canoniche già mappate (`Mention.country`, `Mention.gender`), **senza inferenza/LLM/migrazione**. Onesti sulla copertura: sotto una soglia di rappresentatività mostrano "dato insufficiente" invece di un grafico fuorviante.

## Contesto (dati reali verificati sul DB)
- `country`: valorizzato 13,6% (proj44, Italia-centrico) · 100%-ma-56%-"Unknown"→~44% usabile (proj9: Italy/US/UK/Nigeria).
- `gender`: 22,1% (proj44, F/M ~50-50) · 66,1% (proj9: OTHER/M/F + varianti MALE/FEMALE).
- `language`: ~0% → **scartato**.
- Pattern esistente: `insights.domain_breakdown`/`media_type_breakdown` (pure) + `sql_summary.sql_domain_breakdown`/`sql_media_type_breakdown` (mirror SQL: GROUP BY colonna piana → ri-aggrega/normalizza in Python con lo **stesso** helper → parità byte-identica); `normalize_media_type` è l'helper condiviso; esposti nel summary. Frontend `RankedBarList({title,hint,items:{label,volume}[]})` (top-5+espandi+InfoHint) + `InfoHint`.
- **`gender` NON è in `_MENTION_COLUMNS`** (a differenza di `country`) → l'oracolo puro (che usa `_fetch_rows`) non lo vedrebbe → parità impossibile finché non lo si aggiunge.

## Decisioni (brainstorming)
1. Metrica = **conteggio post per categoria** (come Domini/Tipo media).
2. **Normalizzazione** (helper puri condivisi): `normalize_gender` → {F, M, Altro, (sconosciuto)} (M/MALE→M, F/FEMALE→F, ogni altro valore non vuoto→Altro, vuoto/NULL→(sconosciuto)); `normalize_country` → trim; vuoto o "unknown" (case-insensitive)→(sconosciuto), altrimenti il valore trimmed.
3. **"(sconosciuto)" ESCLUSO dalle barre**, ma la sua quota è riflessa nella copertura.
4. **Gate di rappresentatività = soglia 15%**: se `copertura% = valorizzati/totale < 15` → pannello mostra "Dato insufficiente: solo N% dei post ha il dato"; altrimenti grafico + caption copertura.

---

## Componenti

### 1. Backend — helper + breakdown pure (`app/metrics/insights.py`)
```python
def normalize_country(raw: str | None) -> str:
    s = (raw or "").strip()
    if not s or s.lower() == "unknown":
        return "(sconosciuto)"
    return s

_GENDER_MAP = {"M": "M", "MALE": "M", "F": "F", "FEMALE": "F", "OTHER": "Altro"}
def normalize_gender(raw: str | None) -> str:
    s = (raw or "").strip().upper()
    if not s:
        return "(sconosciuto)"
    return _GENDER_MAP.get(s, "Altro")
```
`country_breakdown(rows, top_n=10)` e `gender_breakdown(rows)` → shape **onesta** `{"items": [{"label","volume"}], "known": int, "total": int}`: itera `rows`, `total=len(rows)`, per riga normalizza; se `(sconosciuto)` salta (non entra nelle barre) ma resta contato nel denominatore; `known += 1` e accumula il conteggio per categoria; `items` ordinati `(-volume, label)` (country troncato a `top_n`; gender ha ≤3 categorie → nessun `top_n`).

### 2. Backend — mirror SQL (`app/metrics/sql_summary.py`)
`sql_country_breakdown(db, conds, top_n=10)` e `sql_gender_breakdown(db, conds)` (specchio di `sql_media_type_breakdown`): `GROUP BY Mention.country`/`Mention.gender` (colonna piana → Postgres-safe) → per `(raw, vol)`: `total += vol`; `cat = normalize_country/gender(raw)`; se `(sconosciuto)` continua; `known += vol`; accumula; stessa costruzione `items`/`sort`/`top_n`. Ritorna la **stessa** shape. Parità byte-identica (stesso helper + stesso sort su entrambi; `total` = `len(rows)` (pura) == `Σ vol` (SQL) sullo stesso insieme filtrato).

### 3. Backend — esporre + colonne + oracolo
- `_MENTION_COLUMNS` (in `app/api/analytics.py`) aggiunge `"gender"` (additivo: `_fetch_rows` lo include; consumer che leggono per chiave intatti).
- `sql_summary` out dict: `"country_breakdown": sql_country_breakdown(db, conds)`, `"gender_breakdown": sql_gender_breakdown(db, conds)`.
- `_oracle_full` (test parità): `s["country_breakdown"] = country_breakdown(rows)`, `s["gender_breakdown"] = gender_breakdown(rows)` (così `test_sql_summary_full_parity` copre le due chiavi).

### 4. Frontend — tipo + RankedBarList.caption + CoveragePanel
- `api.ts`: `BreakdownItem {label:string; volume:number}`; `CoverageBreakdown {items:BreakdownItem[]; known:number; total:number}`; `AnalyticsSummary` += `country_breakdown: CoverageBreakdown` + `gender_breakdown: CoverageBreakdown`.
- `RankedBarList` guadagna prop opzionale `caption?: string` (riga muted sotto le barre/bottone; i chiamanti esistenti Domini/Tipo-media non la passano → invariati).
- Nuovo `components/dashboard/CoveragePanel.tsx`: `{title, hint, breakdown, threshold=15}`; `pct = total? Math.round(known/total*100):0`; se `pct < threshold` → Card con "Dato insufficiente: solo {pct}% dei post ha il dato."; altrimenti `<RankedBarList title hint items={breakdown.items} caption={`Copertura: ${pct}% dei post · "(sconosciuto)" escluso`} />`.
- `Dashboard.tsx`: griglia 2-col `<CoveragePanel title="Geo · Paese" ... breakdown={summary.country_breakdown}/>` | `<CoveragePanel title="Demografia · Genere" ... breakdown={summary.gender_breakdown}/>`, vicino ai pannelli Domini/Tipo media.

## Data flow
`GET /analytics/summary` → `sql_summary` calcola `country_breakdown`/`gender_breakdown` (SQL) → payload → Dashboard passa i due breakdown a `CoveragePanel`, che gate/mostra. Shape **additiva** → consumer pptx/excel/ask/digest intatti.

## Error handling / edge cases
- 0 righe → `total=0`, `pct=0` → sotto soglia → "Dato insufficiente". (Nessuna divisione per zero.)
- `country`/`gender` NULL o vuoto → `(sconosciuto)` → escluso dalle barre, contato nel denominatore.
- Varianti case gender (MALE/FEMALE/M/F) collassate; valori non mappati non vuoti → "Altro" (categoria dichiarata, non mancante).
- `Unknown` country → `(sconosciuto)` (case-insensitive) → escluso.
- Copertura ≥ soglia con `items` vuoti (tutti (sconosciuto) ma pct≥15 — impossibile per costruzione: se tutti (sconosciuto), known=0→pct=0) → non si verifica.

## Testing
- **Helper puri** (`tests/test_insights.py` o nuovo): `normalize_country` (vuoto/"Unknown"/"unknown"→(sconosciuto); "Italy"→"Italy"; "  Italy  "→"Italy"); `normalize_gender` (M/MALE→M; F/FEMALE→F; OTHER→Altro; ""/None→(sconosciuto); "xyz"→Altro).
- **Breakdown pure**: seed di dict-row misti → `country_breakdown`/`gender_breakdown` ritornano `items` (esclusi (sconosciuto), ordinati) + `known`/`total` corretti (non tautologico: `known < total` con righe (sconosciuto)).
- **Parità pura==SQL**: `sql_country_breakdown`/`sql_gender_breakdown` == pure su seed con paesi/generi misti (incl. NULL, "Unknown", varianti case) → shape identica; + `test_sql_summary_full_parity` copre le chiavi via `_oracle_full`. **SMOKE POSTGRES OBBLIGATORIO** (nuovo GROUP BY su country/gender).
- **Frontend**: NIENTE component-test (no jsdom). La logica soglia (`pct = round(known/total*100)`, gate < threshold) è verificata da `npm run build` + smoke live; RankedBarList.caption è additivo.
- **Live smoke** (proj 9 e 44): proj9 Geo (Italy/US/UK…) + Demografia (M/F/Altro) mostrati con copertura ~44%/66%; proj44 Geo (13,6% < 15%) → "Dato insufficiente", Demografia (22%) → mostrata con caption.

## Scope
**In:** `normalize_country`/`normalize_gender` + `country_breakdown`/`gender_breakdown` (pure) + mirror SQL + `gender` in `_MENTION_COLUMNS` + chiavi summary + oracolo parità; `RankedBarList.caption`; `CoveragePanel` (gate 15%); 2 pannelli in Dashboard.
**Fuori:** language (≈0%); geo su mappa/choropleth (barre bastano); incrocio geo×sentiment o gender×sentiment (futuro); city/region (non mappati); inferenza del dato mancante; PPTX (shape additiva, deck invariato); soglia configurabile da UI (costante 15%).

## Open questions
Nessuna (normalizzazione, shape con copertura, soglia 15%, "(sconosciuto)" escluso dalle barre — risolti in brainstorming).

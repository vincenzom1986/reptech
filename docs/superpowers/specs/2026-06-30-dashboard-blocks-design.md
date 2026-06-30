# Redesign "Influencer · Domini · Tipo Media" — Design

**Data:** 2026-06-30
**Branch:** `dashboard-blocks` (off `main` @ 3150a79)

## Goal
Rendere leggibile la sezione Influencer/Domini/Tipo Media della Dashboard insight: tre **blocchi distinti**, **top 5** per blocco con espansione, fix della classifica **Tipo Media** (oggi mostra combo grezze tipo "PHOTO,PHOTO,PHOTO" prive di senso), e un **"?" con tooltip on-hover** per blocco che spiega cosa guardare e come è calcolato.

## Contesto (stato attuale)
- `Mention.media_type` è una **lista per-post** comma-joined (es. `PHOTO,PHOTO,PHOTO,PHOTO` = carosello di 4 foto, `PHOTO,LINK`, `VIDEO,LINK`). `media_type_breakdown` (pura, `insights.py:273`) e `sql_media_type_breakdown` (`sql_summary.py:423`) raggruppano per la **stringa grezza** (solo `.strip()`) → decine di combo, classifica illeggibile, **non cappata**.
- `top_influencers`/`sql_top_influencers` (top_n=10) e `domain_breakdown`/`sql_domain_breakdown` (top_n=10) ok come metrica; il summary li chiama coi default (`sql_summary.py:472-474`).
- Frontend: `TopInfluencers.tsx` (card con tabella: Autore/Impatto[barra]/Follower/Post/Interazioni/Eng.rate/P-N-Neu, mostra TUTTE le righe ricevute) e `DomainMediaPanel.tsx` (UNA card con 2 liste a barre, mostra tutto). Dashboard li monta in `grid md:grid-cols-2`.
- `components/ui/tooltip.tsx` (shadcn) e `@radix-ui/react-tooltip` GIÀ presenti → "?" on-hover senza nuove dipendenze.
- Frontend test = solo funzioni pure/api (niente jsdom/testing-library).

## Decisioni (brainstorming)
1. **Tipo Media (A1):** set distinto per-post collassato; ≥2 tipi diversi → "Misto"; totali ESATTI (1 post = 1 categoria).
2. **3 blocchi distinti**: Influencer (tabella, full-width), Domini, Tipo Media (due card affiancate sotto).
3. **Top 5 + espandi** per blocco; backend `top_n=25` per influencer/domini (così "scorrere gli altri" ha senso).
4. **"?" tooltip** per blocco (shadcn Tooltip).

## Approccio
Helper puro condiviso `normalize_media_type` usato sia dalla pura sia dalla mirror SQL (parità byte-identica). Frontend: un componentino `InfoHint` riusabile + un `RankedBarList` riusabile per i due blocchi a barre; la tabella Influencer estesa con top5/espandi + InfoHint. `DomainMediaPanel` rimosso.

---

## Componenti

### 1. Backend — normalizzazione Tipo Media (`backend/app/metrics/insights.py`)
Nuovo helper puro:
```python
_MEDIA_LABELS = {"PHOTO": "Foto", "VIDEO": "Video", "CAROUSEL": "Carosello", "LINK": "Link", "GIF": "GIF"}

def normalize_media_type(raw: str | None) -> str:
    if not raw or not raw.strip():
        return "(sconosciuto)"
    tokens = [t.strip().upper() for t in raw.split(",") if t.strip()]
    if not tokens:
        return "(sconosciuto)"
    distinct = set(tokens)
    if len(distinct) > 1:
        return "Misto"
    tok = next(iter(distinct))
    return _MEDIA_LABELS.get(tok, tok.title())
```
Riscrivi `media_type_breakdown(rows)` per contare i **post** per categoria normalizzata:
```python
def media_type_breakdown(rows):
    c: dict[str, int] = {}
    for r in rows:
        cat = normalize_media_type(r.get("media_type"))
        c[cat] = c.get(cat, 0) + 1
    out = [{"media_type": k, "volume": v} for k, v in c.items()]
    out.sort(key=lambda x: (-x["volume"], x["media_type"]))
    return out
```

### 2. Backend — mirror SQL parità (`backend/app/metrics/sql_summary.py`)
`sql_media_type_breakdown`: GROUP BY sul raw, poi ri-aggrega in Python con lo **stesso** `normalize_media_type` (import da `app.metrics.insights`):
```python
from app.metrics.insights import normalize_media_type  # in testa al file

def sql_media_type_breakdown(db: Session, conds: list) -> list:
    rows = db.execute(
        select(Mention.media_type, func.count().label("vol")).where(*conds).group_by(Mention.media_type)
    ).all()
    c: dict[str, int] = {}
    for mt, vol in rows:
        cat = normalize_media_type(mt)
        c[cat] = c.get(cat, 0) + int(vol)
    out = [{"media_type": k, "volume": v} for k, v in c.items()]
    out.sort(key=lambda x: (-x["volume"], x["media_type"]))
    return out
```
(Verifica assenza di import circolari: `insights.py` non importa `sql_summary` → ok.)
Nel dict del summary, bumpa il cap di influencer/domini: `sql_top_influencers(db, conds, top_n=25)` e `sql_domain_breakdown(db, conds, top_n=25)`.

### 3. Frontend — `InfoHint.tsx` (nuovo, riusabile)
Piccolo "?" (lucide `HelpCircle`/`Info`) avvolto in `Tooltip`+`TooltipProvider`+`TooltipTrigger`+`TooltipContent` (shadcn). Prop: `text: string`. Reso accanto al titolo del blocco.

### 4. Frontend — `RankedBarList.tsx` (nuovo, riusabile)
Card con: titolo + `InfoHint`; lista a barre orizzontali (label + barra proporzionale al max + valore); **top 5** di default, toggle "Mostra altri (N) ▾ / Mostra meno ▴" (stato `useState`) che mostra il resto; empty state "nessun dato". Props: `title`, `hint`, `items: {label: string; volume: number}[]`. Usato per Domini (label=domain) e Tipo Media (label=media_type).

### 5. Frontend — `TopInfluencers.tsx` (esteso)
Aggiungi `InfoHint` nell'header; mostra **5** righe di default + toggle "Mostra altri (N)/Mostra meno" (stato) per scorrere il resto. Tabella invariata nelle colonne.

### 6. Frontend — `Dashboard.tsx` + rimozione `DomainMediaPanel.tsx`
- Rimuovi `DomainMediaPanel`.
- Sezione: `<TopInfluencers …/>` su riga **full-width**; sotto, `<div className="grid gap-4 md:grid-cols-2">` con `<RankedBarList title="Domini" hint=… items={domains.map(d=>({label:d.domain,volume:d.volume}))} />` e `<RankedBarList title="Tipo media" hint=… items={media.map(m=>({label:m.media_type,volume:m.volume}))} />`.

**Testi tooltip:**
- Influencer: "Classifica per Impatto (0–100): combina follower (60%) e interazioni (40%) normalizzati (log + min-max) per smorzare gli outlier. Autori anonimi/placeholder esclusi."
- Domini: "I domini web più citati nelle conversazioni (dai link condivisi). Volume = numero di menzioni."
- Tipo media: "Tipo di contenuto dei post. Più foto in un post = 'Foto'; post con più tipi diversi = 'Misto'. Volume = numero di post."

## Data flow
`GET /analytics/summary` → `sql_*` (influencer/domini top_n=25, media normalizzato A1) → JSON → Dashboard → 3 blocchi (top5 + espandi) con tooltip.

## Error handling / edge cases
- media_type null/vuoto → "(sconosciuto)"; combo di soli duplicati ("PHOTO,PHOTO") → "Foto"; ≥2 tipi diversi → "Misto".
- Blocchi con <5 elementi → nessun toggle "Mostra altri".
- Empty states invariati ("nessun dato").
- Parità pure==SQL preservata (stesso helper, GROUP BY su colonna piana).

## Testing
- Backend `test_summary_enrichment.py` (o nuovo): `normalize_media_type` casi (singolo, ripetuti→singolo, misto→"Misto", null/vuoto→"(sconosciuto)", token sconosciuto→Title); `media_type_breakdown` puro conta i post per categoria; **parità** `media_type_breakdown(_fetch_rows) == sql_media_type_breakdown(conds)` su dati seed con combo; **smoke Postgres reale** (throwaway :5544) della parità (GROUP BY raw Postgres-safe).
- Frontend: niente component-test (top5/espandi = stato; nessuna nuova logica pura significativa) → coperto da `npm run build` (tsc, nuove props/componenti) + e2e live. Se serve una funzione pura per il top-5 slice, è banale e non separata.
- Suite backend verde; vitest+build verdi.

## Scope
**In:** `normalize_media_type` + riscrittura `media_type_breakdown`/`sql_media_type_breakdown` (A1); bump top_n=25 influencer/domini; `InfoHint` + `RankedBarList`; `TopInfluencers` con top5/espandi+?; Dashboard ricomposta; rimozione `DomainMediaPanel`.
**Fuori:** drill-down sui singoli elementi; grafici; modifica delle metriche Impatto/Domini; cambi al wordcloud/altri pannelli; cache.

## Open questions
Nessuna (A1, layout, top5/espandi, tooltip risolti in brainstorming).

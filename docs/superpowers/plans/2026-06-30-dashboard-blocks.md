# Redesign "Influencer · Domini · Tipo Media" — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Tre blocchi distinti (Influencer / Domini / Tipo Media) con top-5 + espansione e tooltip "?", e fix della classifica Tipo Media (normalizzazione semantica della lista media per-post).

**Architecture:** Backend: helper puro `normalize_media_type` condiviso da pura (`insights.py`) e mirror SQL (`sql_summary.py`) → parità byte-identica; bump top_n=25. Frontend: componenti riusabili `InfoHint` + `RankedBarList`, `TopInfluencers` esteso, Dashboard ricomposta, `DomainMediaPanel` rimosso.

**Tech Stack:** FastAPI, SQLAlchemy, React+TS, shadcn/ui (Tooltip esistente), lucide-react.

## Global Constraints
- Parità pure==SQL byte-identica: `media_type_breakdown` (pura) e `sql_media_type_breakdown` (SQL) usano lo STESSO `normalize_media_type`; SQL fa GROUP BY sul valore RAW poi ri-aggrega in Python.
- Rispettare i filtri globali (date/canale/exclude_spam/exclude_duplicates) — già passati come `conds`/`_fetch_rows`; non cambiare.
- **Smoke Postgres reale OBBLIGATORIO** (Task 1): throwaway `ri-citest-db` :5544, MAI il DB reale `researchinsight-db-1`. Niente `timeout` su macOS → `perl -e 'alarm 240; exec @ARGV' <cmd>`.
- Frontend: NESSUN component-test (no jsdom/testing-library) — la logica testabile è solo backend; top-5/espandi è stato UI coperto da `npm run build` + e2e.
- Backend test: `cd backend && .venv/bin/python -m pytest`. Frontend: `cd frontend && npx vitest run && npm run build`. `.venv/bin/python` (bare `python` non in PATH).
- Trailer ESATTO: `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

## File Structure
- `backend/app/metrics/insights.py` — `normalize_media_type` + riscrittura `media_type_breakdown`.
- `backend/app/metrics/sql_summary.py` — `sql_media_type_breakdown` (usa helper) + bump top_n=25 nei call-site del summary.
- `backend/tests/test_media_type_breakdown.py` (NUOVO) — unit + parità + combo.
- `frontend/src/components/dashboard/InfoHint.tsx` (NUOVO).
- `frontend/src/components/dashboard/RankedBarList.tsx` (NUOVO).
- `frontend/src/components/dashboard/TopInfluencers.tsx` — InfoHint + top5/espandi.
- `frontend/src/components/dashboard/Dashboard.tsx` — ricompone la sezione.
- `frontend/src/components/dashboard/DomainMediaPanel.tsx` — RIMOSSO.

---

### Task 1: Backend — normalizzazione Tipo Media + parità + top_n

**Files:**
- Modify: `backend/app/metrics/insights.py` (`normalize_media_type`, `media_type_breakdown`)
- Modify: `backend/app/metrics/sql_summary.py` (`sql_media_type_breakdown`, call-site top_n)
- Test: `backend/tests/test_media_type_breakdown.py` (nuovo)

**Interfaces:**
- Produces: `normalize_media_type(raw: str | None) -> str`; `media_type_breakdown(rows) -> list[{media_type,volume}]` (volume = n. post per categoria).

- [ ] **Step 1: Test (unit + breakdown + parità)** — crea `backend/tests/test_media_type_breakdown.py`:
```python
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.models import Project, Mention
from app.metrics.insights import normalize_media_type, media_type_breakdown
from app.metrics.sql_summary import sql_media_type_breakdown, _summary_where


def test_normalize_media_type_cases():
    assert normalize_media_type(None) == "(sconosciuto)"
    assert normalize_media_type("") == "(sconosciuto)"
    assert normalize_media_type("   ") == "(sconosciuto)"
    assert normalize_media_type("PHOTO") == "Foto"
    assert normalize_media_type("photo") == "Foto"          # case-insensitive
    assert normalize_media_type("PHOTO,PHOTO,PHOTO,PHOTO") == "Foto"  # ripetuti → singolo
    assert normalize_media_type("VIDEO") == "Video"
    assert normalize_media_type("CAROUSEL") == "Carosello"
    assert normalize_media_type("LINK") == "Link"
    assert normalize_media_type("GIF") == "GIF"
    assert normalize_media_type("PHOTO,LINK") == "Misto"     # tipi diversi → Misto
    assert normalize_media_type("VIDEO,PHOTO") == "Misto"
    assert normalize_media_type(" \tnews\t ") == "News"      # token sconosciuto → Title
    assert normalize_media_type("post") == "Post"


def test_media_type_breakdown_counts_posts_per_category():
    rows = [
        {"media_type": "PHOTO,PHOTO,PHOTO"},   # Foto
        {"media_type": "PHOTO"},               # Foto
        {"media_type": "VIDEO"},               # Video
        {"media_type": "PHOTO,LINK"},          # Misto
        {"media_type": None},                  # (sconosciuto)
    ]
    out = media_type_breakdown(rows)
    as_dict = {d["media_type"]: d["volume"] for d in out}
    assert as_dict == {"Foto": 2, "Video": 1, "Misto": 1, "(sconosciuto)": 1}
    # ordinamento: volume desc, poi label asc
    assert out[0]["media_type"] == "Foto" and out[0]["volume"] == 2


def test_pure_sql_parity_with_combos(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="MT", org_id=db_org_id); s.add(p); s.flush()
        combos = ["PHOTO,PHOTO,PHOTO,PHOTO", "PHOTO", "VIDEO", "PHOTO,LINK",
                  "VIDEO,LINK", None, "CAROUSEL", "photo"]
        for i, mt in enumerate(combos):
            s.add(Mention(project_id=p.id, author_handle=f"a{i}", media_type=mt,
                          reach=1, sentiment=0.0,
                          published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)))
        s.commit()
        pid = p.id
    with S() as s:
        conds = _summary_where(pid, None, None, None)
        sql_out = sql_media_type_breakdown(s, conds)
        # pure oracle sulle stesse righe
        rows = [{"media_type": mt} for mt in combos]
        pure_out = media_type_breakdown(rows)
        assert sql_out == pure_out  # byte-identico
        assert {d["media_type"] for d in sql_out} == {"Foto", "Video", "Misto", "(sconosciuto)", "Carosello"}
```

- [ ] **Step 2: Esegui → falliscono (helper assente)**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_media_type_breakdown.py -q`
Expected: FAIL (ImportError `normalize_media_type`).

- [ ] **Step 3: Implementa in `insights.py`** — sostituisci l'attuale `media_type_breakdown` (`insights.py:273`) e aggiungi l'helper sopra di essa:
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


def media_type_breakdown(rows):
    c: dict[str, int] = {}
    for r in rows:
        cat = normalize_media_type(r.get("media_type"))
        c[cat] = c.get(cat, 0) + 1
    out = [{"media_type": mt, "volume": v} for mt, v in c.items()]
    out.sort(key=lambda x: (-x["volume"], x["media_type"]))
    return out
```

- [ ] **Step 4: Implementa la mirror in `sql_summary.py`** — in testa al file aggiungi `from app.metrics.insights import normalize_media_type` (vicino agli altri import `from app.metrics...`). Sostituisci il corpo di `sql_media_type_breakdown` (`sql_summary.py:423`):
```python
def sql_media_type_breakdown(db: Session, conds: list) -> list:
    # GROUP BY sul valore RAW (Postgres-valido), poi ri-aggrega in Python con
    # lo STESSO normalize_media_type della pura → parità byte-identica.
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

- [ ] **Step 5: Bump top_n nei call-site del summary** — in `sql_summary.py` (intorno a riga 472-473) cambia:
```python
        "top_influencers": sql_top_influencers(db, conds, top_n=25),
        "domain_breakdown": sql_domain_breakdown(db, conds, top_n=25),
```
(lascia `"media_type_breakdown": sql_media_type_breakdown(db, conds),` invariato — A1 produce poche categorie.)

- [ ] **Step 6: Esegui i nuovi test (SQLite) → passano**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_media_type_breakdown.py -q`
Expected: PASS (3 test).

- [ ] **Step 7: Suite intera (SQLite) verde** — verifica che i test di parità esistenti (`test_summary_enrichment.py`, `test_sql_summary.py`) restino verdi (sono self-consistenti pure==SQL, entrambi usano il nuovo helper).

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest -q`
Expected: PASS (intera suite).

- [ ] **Step 8: Smoke Postgres (throwaway :5544, MAI il DB reale)**
```bash
docker rm -f ri-citest-db 2>/dev/null
docker run -d --name ri-citest-db -e POSTGRES_USER=postgres -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=ri_citest -p 5544:5432 postgres:16
for i in $(seq 1 30); do docker exec ri-citest-db pg_isready -U postgres -d ri_citest >/dev/null 2>&1 && break; sleep 1; done
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend
TEST_DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5544/ri_citest perl -e 'alarm 240; exec @ARGV' .venv/bin/python -m pytest tests/test_media_type_breakdown.py tests/test_sql_summary.py tests/test_summary_enrichment.py -q
docker rm -f ri-citest-db
```
Expected: PASS su Postgres (GROUP BY su `media_type` raw è Postgres-safe). Se rosso → bug Postgres-only da fixare qui.

- [ ] **Step 9: Commit**
```bash
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight
git add backend/app/metrics/insights.py backend/app/metrics/sql_summary.py backend/tests/test_media_type_breakdown.py
git commit -m "$(printf 'feat(dashboard): normalizza Tipo Media (set distinto/Misto) + top_n=25 influencer/domini\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

### Task 2: Frontend — 3 blocchi distinti, top5/espandi, tooltip "?"

**Files:**
- Create: `frontend/src/components/dashboard/InfoHint.tsx`
- Create: `frontend/src/components/dashboard/RankedBarList.tsx`
- Modify: `frontend/src/components/dashboard/TopInfluencers.tsx`
- Modify: `frontend/src/components/dashboard/Dashboard.tsx`
- Delete: `frontend/src/components/dashboard/DomainMediaPanel.tsx`

**Interfaces:**
- Consumes: `summary.top_influencers`, `summary.domain_breakdown` (`{domain,volume}[]`), `summary.media_type_breakdown` (`{media_type,volume}[]`) da `AnalyticsSummary` (api.ts); shadcn `Tooltip` (`@/components/ui/tooltip`).
- Produces: `InfoHint({text})`; `RankedBarList({title, hint, items})` con `items: {label: string; volume: number}[]`.

- [ ] **Step 1: `InfoHint.tsx`** — crea:
```tsx
import { HelpCircle } from "lucide-react";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";

export function InfoHint({ text }: { text: string }) {
  return (
    <TooltipProvider delayDuration={150}>
      <Tooltip>
        <TooltipTrigger asChild>
          <button type="button" aria-label="Info" className="text-muted-foreground hover:text-foreground">
            <HelpCircle className="h-3.5 w-3.5" />
          </button>
        </TooltipTrigger>
        <TooltipContent className="max-w-xs text-xs leading-snug">{text}</TooltipContent>
      </Tooltip>
    </TooltipProvider>
  );
}
```

- [ ] **Step 2: `RankedBarList.tsx`** — crea (top-5 + espandi):
```tsx
import { useState } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { InfoHint } from "./InfoHint";

export function RankedBarList({ title, hint, items }: {
  title: string; hint: string; items: { label: string; volume: number }[];
}) {
  const [expanded, setExpanded] = useState(false);
  const max = Math.max(1, ...items.map((i) => i.volume));
  const shown = expanded ? items : items.slice(0, 5);
  const rest = items.length - 5;
  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="flex items-center gap-1.5 text-sm font-medium">
          {title}
          <InfoHint text={hint} />
        </CardTitle>
      </CardHeader>
      <CardContent>
        <ul className="space-y-1.5 text-sm">
          {items.length === 0 && <li className="text-muted-foreground">nessun dato</li>}
          {shown.map((it, i) => (
            <li key={i} className="flex items-center gap-2">
              <span className="w-36 shrink-0 truncate">{it.label}</span>
              <span className="h-2 rounded-full bg-chart" style={{ width: `${(it.volume / max) * 100}%`, minWidth: 4 }} />
              <span className="ml-auto shrink-0 text-xs text-muted-foreground">{it.volume.toLocaleString("it-IT")}</span>
            </li>
          ))}
        </ul>
        {rest > 0 && (
          <button type="button" onClick={() => setExpanded((v) => !v)}
            className="mt-2 text-xs font-medium text-primary hover:underline">
            {expanded ? "Mostra meno ▴" : `Mostra altri (${rest}) ▾`}
          </button>
        )}
      </CardContent>
    </Card>
  );
}
```

- [ ] **Step 3: `TopInfluencers.tsx` — InfoHint + top5/espandi** — modifica il componente:
  - In testa: `import { useState } from "react";` e `import { InfoHint } from "./InfoHint";`.
  - Header: `<CardTitle className="flex items-center gap-1.5 text-sm font-medium">Influencer <InfoHint text="Classifica per Impatto (0–100): combina follower (60%) e interazioni (40%) normalizzati (log + min-max) per smorzare gli outlier. Autori anonimi/placeholder esclusi." /></CardTitle>`.
  - Stato + slice: dentro il componente, `const [expanded, setExpanded] = useState(false);` e `const shown = expanded ? data : data.slice(0, 5);` `const rest = data.length - 5;`. Nel `<tbody>` itera su `shown` invece di `data`. Dopo la tabella (dentro `CardContent`, fuori dal `div.overflow-x-auto`), aggiungi:
```tsx
{rest > 0 && (
  <button type="button" onClick={() => setExpanded((v) => !v)}
    className="mt-2 text-xs font-medium text-primary hover:underline">
    {expanded ? "Mostra meno ▴" : `Mostra altri (${rest}) ▾`}
  </button>
)}
```

- [ ] **Step 4: `Dashboard.tsx` — ricompone la sezione + rimuove DomainMediaPanel** — sostituisci il blocco attuale:
```tsx
      <div className="grid gap-4 md:grid-cols-2">
        <TopInfluencers data={summary.top_influencers ?? []} />
        <DomainMediaPanel
          domains={summary.domain_breakdown ?? []}
          mediaTypes={summary.media_type_breakdown ?? []}
        />
      </div>
```
con:
```tsx
      <TopInfluencers data={summary.top_influencers ?? []} />
      <div className="grid gap-4 md:grid-cols-2">
        <RankedBarList
          title="Domini"
          hint="I domini web più citati nelle conversazioni (dai link condivisi). Volume = numero di menzioni."
          items={(summary.domain_breakdown ?? []).map((d) => ({ label: d.domain, volume: d.volume }))}
        />
        <RankedBarList
          title="Tipo media"
          hint="Tipo di contenuto dei post. Più foto in un post = 'Foto'; post con più tipi diversi = 'Misto'. Volume = numero di post."
          items={(summary.media_type_breakdown ?? []).map((m) => ({ label: m.media_type, volume: m.volume }))}
        />
      </div>
```
  - Aggiorna gli import: rimuovi `import { DomainMediaPanel } from "./DomainMediaPanel";`, aggiungi `import { RankedBarList } from "./RankedBarList";`.

- [ ] **Step 5: Cancella `DomainMediaPanel.tsx`**
```bash
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight
git rm frontend/src/components/dashboard/DomainMediaPanel.tsx
```
(verifica con `grep -rn DomainMediaPanel frontend/src` che non ci siano altri riferimenti.)

- [ ] **Step 6: vitest + build**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/frontend && npx vitest run && npm run build`
Expected: test esistenti verdi (nessuno tocca questi componenti) + build OK (tsc senza errori: nuovi componenti, props, import rimossi).

- [ ] **Step 7: Commit**
```bash
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight
git add frontend/src/components/dashboard/InfoHint.tsx frontend/src/components/dashboard/RankedBarList.tsx frontend/src/components/dashboard/TopInfluencers.tsx frontend/src/components/dashboard/Dashboard.tsx
git commit -m "$(printf 'feat(dashboard): 3 blocchi distinti (Influencer/Domini/Tipo media) con top5/espandi + tooltip\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```
(la cancellazione di DomainMediaPanel.tsx è già staged da `git rm` allo Step 5 — entra in questo commit.)

---

## Self-Review (compilata)
**Spec coverage:** A1 normalizzazione → Task 1 (helper+pure+SQL+parità+smoke); bump top_n=25 → Task 1 Step 5; 3 blocchi distinti + top5/espandi → Task 2 (RankedBarList + TopInfluencers + Dashboard); tooltip "?" → Task 2 (InfoHint, testi dalla spec); rimozione DomainMediaPanel → Task 2 Step 5. Fuori scope (drill-down/grafici/metriche) NON in alcun task ✓.

**Placeholder scan:** codice completo per helper, breakdown, mirror, e tutti i componenti. Nessun "TBD". Gli `import`/righe da modificare hanno riferimenti di riga indicativi + il codice esatto da inserire.

**Type consistency:** `normalize_media_type(raw)->str` usato identico in pure+SQL; `media_type_breakdown`/`sql_media_type_breakdown` ritornano `[{media_type,volume}]` (invariato come shape → frontend `summary.media_type_breakdown` resta `{media_type,volume}[]`); `RankedBarList` props `items:{label,volume}[]` con map da domain/media_type in Dashboard; `InfoHint({text})` usato da RankedBarList e TopInfluencers.

**Rischi:** (a) import circolare insights↔sql_summary: verificato assente (insights non importa sql_summary). (b) i test di parità esistenti restano verdi perché self-consistenti (pure==SQL, entrambi nuovo helper) — Task 1 Step 7 lo conferma. (c) Postgres GROUP BY su colonna piana `media_type` → safe; smoke obbligatorio Step 8. (d) shadcn Tooltip richiede Provider → incluso dentro InfoHint.

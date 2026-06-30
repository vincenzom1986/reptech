# Dashboard polish round 2 + copy chiavi LLM — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Sentiment per canale, tema negativo evidente sul "Sentiment nel tempo", pulizia barre ridondanti, "?" sul grafico Temi, copy chiavi LLM accurato per-org.

**Architecture:** Backend: estendi `channel_breakdown` (pura `aggregate.py` + SQL `sql_summary.py`) con split sentiment, parità byte-identica via le stesse soglie `_bucket_sentiment`/`case`. Frontend: edit di presentazione su 6 file (api.ts + 5 componenti), verificati da build (niente component-test).

**Tech Stack:** FastAPI/SQLAlchemy, React+TS, Recharts, shadcn/ui.

## Global Constraints
- **Parità pure==SQL byte-identica** per `channel_breakdown`: stesse soglie sentiment (`>0.33`→pos, `<-0.33`→neg, `[-0.33,0.33]`&not-null→neu, None→escluso). Test esistente `test_channels_authors_posts_parity` la verifica.
- **Smoke Postgres reale OBBLIGATORIO** (Task 1): throwaway `ri-citest-db` :5544, MAI il DB reale `researchinsight-db-1`; no `timeout` su macOS → `perl -e 'alarm 240; exec @ARGV' <cmd>`.
- **Frontend: NIENTE component-test** (no jsdom/testing-library) → verifica = `npx vitest run` (esistenti verdi) + `npm run build` (tsc).
- `InfoHint` già esiste in `frontend/src/components/dashboard/InfoHint.tsx`.
- Backend: `cd backend && .venv/bin/python -m pytest`. Frontend: `cd frontend && npx vitest run && npm run build`. `.venv/bin/python` (bare `python` non in PATH).
- Trailer ESATTO: `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

## File Structure
- `backend/app/metrics/aggregate.py` — pura `channel_breakdown` + sentiment.
- `backend/app/metrics/sql_summary.py` — SQL `channel_breakdown` + sentiment.
- `backend/tests/test_sql_summary.py` — asserzione sentiment nel test di parità.
- `frontend/src/api.ts` — `ChannelPoint.sentiment`.
- `frontend/src/components/dashboard/{ChannelList,ConversationTypes,SentimentOverTime}.tsx`.
- `frontend/src/components/themes/ThemeBubble.tsx` — InfoHint.
- `frontend/src/components/settings/SettingsPanel.tsx` — copy.

---

### Task 1: Backend — sentiment per canale (parità pure==SQL)

**Files:**
- Modify: `backend/app/metrics/aggregate.py` (`channel_breakdown`, ~`:57-64`)
- Modify: `backend/app/metrics/sql_summary.py` (`channel_breakdown`, `:91`)
- Test: `backend/tests/test_sql_summary.py` (estendi `test_channels_authors_posts_parity`)

**Interfaces:**
- Produces: `channel_breakdown` (pura e SQL) → `[{"channel", "volume", "sentiment": {"pos","neu","neg"}}]`, sort `(-volume, str(channel))`.

- [ ] **Step 1: estendi l'asserzione del test** — in `backend/tests/test_sql_summary.py`, dentro `test_channels_authors_posts_parity`, dopo `assert channel_breakdown(db, conds) == oracle["channel_breakdown"]` aggiungi:
```python
    cb = channel_breakdown(db, conds)
    assert cb, "atteso almeno un canale nel seed"
    for entry in cb:
        s = entry["sentiment"]
        assert set(s.keys()) == {"pos", "neu", "neg"}
        assert s["pos"] + s["neu"] + s["neg"] <= entry["volume"]  # gli 'unknown' non contano
```

- [ ] **Step 2: esegui → fallisce (channel_breakdown senza `sentiment`)**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_sql_summary.py::test_channels_authors_posts_parity -q`
Expected: FAIL (KeyError `sentiment` / chiavi mancanti).

- [ ] **Step 3: estendi la pura `aggregate.channel_breakdown`** — in `backend/app/metrics/aggregate.py` sostituisci il blocco `channel_acc`/`channel_breakdown`:
```python
    channel_acc: dict = defaultdict(lambda: {"volume": 0, "pos": 0, "neu": 0, "neg": 0})
    for r in rows:
        ch = r.get("channel")
        channel_acc[ch]["volume"] += 1
        b = _bucket_sentiment(r.get("sentiment"))
        if b == "positive":
            channel_acc[ch]["pos"] += 1
        elif b == "negative":
            channel_acc[ch]["neg"] += 1
        elif b == "neutral":
            channel_acc[ch]["neu"] += 1
        # "unknown" (sentiment None) non conta in nessun bucket
    channel_breakdown = [
        {"channel": ch, "volume": v["volume"],
         "sentiment": {"pos": v["pos"], "neu": v["neu"], "neg": v["neg"]}}
        for ch, v in sorted(channel_acc.items(), key=lambda kv: (-kv[1]["volume"], str(kv[0])))
    ]
```

- [ ] **Step 4: estendi la SQL `sql_summary.channel_breakdown`** — in `backend/app/metrics/sql_summary.py` sostituisci il corpo di `channel_breakdown` (`:91`). (`case`/`and_` sono già importati — usati da `conversation_types`.)
```python
def channel_breakdown(db: Session, conds: list) -> list:
    pos = func.sum(case((Mention.sentiment > 0.33, 1), else_=0))
    neg = func.sum(case((Mention.sentiment < -0.33, 1), else_=0))
    neu = func.sum(case(
        (and_(Mention.sentiment.isnot(None), Mention.sentiment <= 0.33, Mention.sentiment >= -0.33), 1),
        else_=0,
    ))
    rows = db.execute(
        select(Mention.channel.label("ch"), func.count().label("vol"),
               pos.label("pos"), neg.label("neg"), neu.label("neu"))
        .where(*conds).group_by(Mention.channel)
    ).all()
    items = [
        {"channel": r.ch, "volume": int(r.vol),
         "sentiment": {"pos": int(r.pos or 0), "neu": int(r.neu or 0), "neg": int(r.neg or 0)}}
        for r in rows
    ]
    items.sort(key=lambda x: (-x["volume"], str(x["channel"])))
    return items
```

- [ ] **Step 5: esegui i test (SQLite) → passano**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_sql_summary.py -q`
Expected: PASS (parità + nuove asserzioni).

- [ ] **Step 6: suite intera (SQLite) verde**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest -q`
Expected: PASS.

- [ ] **Step 7: Smoke Postgres (throwaway :5544, MAI il DB reale)**
```bash
docker rm -f ri-citest-db 2>/dev/null
docker run -d --name ri-citest-db -e POSTGRES_USER=postgres -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=ri_citest -p 5544:5432 postgres:16
for i in $(seq 1 30); do docker exec ri-citest-db pg_isready -U postgres -d ri_citest >/dev/null 2>&1 && break; sleep 1; done
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend
TEST_DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5544/ri_citest perl -e 'alarm 240; exec @ARGV' .venv/bin/python -m pytest tests/test_sql_summary.py -q
docker rm -f ri-citest-db
```
Expected: PASS su Postgres (GROUP BY su `channel` + `case` su `sentiment` → Postgres-safe).

- [ ] **Step 8: Commit**
```bash
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight
git add backend/app/metrics/aggregate.py backend/app/metrics/sql_summary.py backend/tests/test_sql_summary.py
git commit -m "$(printf 'feat(dashboard): split sentiment per canale in channel_breakdown (pura+SQL, parita)\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

### Task 2: Frontend — pannelli sentiment, tooltip tema negativo, "?" Temi, copy chiavi

**Files:**
- Modify: `frontend/src/api.ts` (`ChannelPoint`)
- Modify: `frontend/src/components/dashboard/ChannelList.tsx`
- Modify: `frontend/src/components/dashboard/ConversationTypes.tsx`
- Modify: `frontend/src/components/dashboard/SentimentOverTime.tsx`
- Modify: `frontend/src/components/themes/ThemeBubble.tsx`
- Modify: `frontend/src/components/settings/SettingsPanel.tsx`

**Interfaces:**
- Consumes: `summary.channel_breakdown[].sentiment` (Task 1); `InfoHint` (`@/components/dashboard/InfoHint`).

- [ ] **Step 1: `api.ts` — `ChannelPoint.sentiment`** — sostituisci la riga `export interface ChannelPoint { channel: string | null; volume: number }` con:
```ts
export interface ChannelPoint { channel: string | null; volume: number; sentiment: { pos: number; neu: number; neg: number } }
```

- [ ] **Step 2: `ChannelList.tsx` — barra sentiment + totale** — sostituisci il `<li>` (la barra `bg-chart`) con una barra il cui **width** resta proporzionale al volume ma il **fill** è lo split sentiment:
```tsx
          {data.map((d, i) => {
            const t = d.sentiment.pos + d.sentiment.neu + d.sentiment.neg || 1;
            const pct = (n: number) => `${(n / t) * 100}%`;
            return (
              <li key={i} className="flex items-center gap-2">
                <span className="w-28 shrink-0 truncate">{d.channel ?? "(n/d)"}</span>
                <span className="flex h-2 overflow-hidden rounded-full bg-muted" style={{ width: `${(d.volume / max) * 100}%`, minWidth: 8 }}>
                  <span className="bg-pos" style={{ width: pct(d.sentiment.pos) }} />
                  <span className="bg-neu" style={{ width: pct(d.sentiment.neu) }} />
                  <span className="bg-neg" style={{ width: pct(d.sentiment.neg) }} />
                </span>
                <span className="ml-auto shrink-0 text-xs text-muted-foreground">{d.volume.toLocaleString("it-IT")}</span>
              </li>
            );
          })}
```
(Tieni `const max = Math.max(1, ...data.map((d) => d.volume));` invariato.)

- [ ] **Step 3: `ConversationTypes.tsx` — rimuovi la barra monocolore** — elimina la riga:
```tsx
                  <span className="h-2 rounded-full bg-chart" style={{ width: `${(d.volume / max) * 100}%`, minWidth: 4 }} />
```
La riga diventa `<div className="flex items-center gap-2">` con solo `label` + `<span className="ml-auto …">{volume · share%}</span>`. **Rimuovi anche** `const max = Math.max(1, ...data.map((d) => d.volume));` (ora inutilizzato → errore tsc `noUnusedLocals`). Lascia invariati barra sentiment, riga %, riga interazioni.

- [ ] **Step 4: `SentimentOverTime.tsx` — gradiente + tema negativo evidente** — (a) dentro `<AreaChart …>` aggiungi i gradienti e usali come `fill`:
```tsx
            <defs>
              <linearGradient id="gradPos" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="hsl(var(--pos))" stopOpacity={0.55} />
                <stop offset="100%" stopColor="hsl(var(--pos))" stopOpacity={0.08} />
              </linearGradient>
              <linearGradient id="gradNeu" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="hsl(var(--neu))" stopOpacity={0.5} />
                <stop offset="100%" stopColor="hsl(var(--neu))" stopOpacity={0.08} />
              </linearGradient>
              <linearGradient id="gradNeg" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="hsl(var(--neg))" stopOpacity={0.55} />
                <stop offset="100%" stopColor="hsl(var(--neg))" stopOpacity={0.08} />
              </linearGradient>
            </defs>
```
e cambia i `fill` delle tre `Area`: `fill="url(#gradPos)"` / `fill="url(#gradNeu)"` / `fill="url(#gradNeg)"` (rimuovi `fillOpacity={0.35}` dalle tre Area). Rendi i ReferenceDot più evidenti: `r={6}` e `strokeWidth={2}`.
(b) Sostituisci il blocco `theme` + il render nel `Tooltip` content così da evidenziare il picco:
```tsx
              const isNeg = !!extremes && ws === extremes.negative.week_start;
              const isPos = !!extremes && ws === extremes.positive.week_start;
              const peakTheme = isNeg ? extremes!.negative.theme : isPos ? extremes!.positive.theme : null;
              return (
                <div className="rounded-md border border-border bg-background px-2 py-1 text-xs shadow-sm">
                  <div className="font-medium">{ws}</div>
                  {payload.map((p, i) => <div key={p.name || i} style={{ color: p.color }}>{p.name}: {p.value}</div>)}
                  {isNeg && <div className="mt-0.5 font-medium text-neg">▼ Picco negativi · Tema: {peakTheme ?? "—"}</div>}
                  {isPos && <div className="mt-0.5 font-medium text-pos">▲ Picco positivi · Tema: {peakTheme ?? "—"}</div>}
                </div>
              );
```
(rimuovi il vecchio `const theme = …` e il vecchio `{theme && …}`.)

- [ ] **Step 5: `themes/ThemeBubble.tsx` — InfoHint** — aggiungi l'import `import { InfoHint } from "@/components/dashboard/InfoHint";` e sostituisci il `CardTitle`:
```tsx
        <CardTitle className="flex items-center gap-1.5 text-sm font-medium">
          Temi: volume × sentiment × reach
          <InfoHint text="Ogni bolla è un tema. Orizzontale = volume (n. menzioni); verticale = sentiment medio (−1 negativo … +1 positivo); dimensione = reach totale. In alto a destra: temi molto discussi e positivi; in basso: negativi." />
        </CardTitle>
```

- [ ] **Step 6: `settings/SettingsPanel.tsx` — copy chiavi** — sostituisci il testo del `<p>` (riga ~46):
```tsx
            Le chiavi sono cifrate e valgono per la tua organizzazione; hanno precedenza su quelle in <code>.env</code>. Possono gestirle solo admin/owner. Il modello si sceglie per funzione (Report/Temi/Ask).
```

- [ ] **Step 7: vitest + build**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/frontend && npx vitest run && npm run build`
Expected: test esistenti verdi + build OK (tsc: `ChannelPoint.sentiment` usato in ChannelList; nessun `max` inutilizzato in ConversationTypes; import InfoHint risolto).

- [ ] **Step 8: Commit**
```bash
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight
git add frontend/src/api.ts frontend/src/components/dashboard/ChannelList.tsx frontend/src/components/dashboard/ConversationTypes.tsx frontend/src/components/dashboard/SentimentOverTime.tsx frontend/src/components/themes/ThemeBubble.tsx frontend/src/components/settings/SettingsPanel.tsx
git commit -m "$(printf 'feat(dashboard): barra sentiment canali, tema negativo evidente, ? su Temi, copy chiavi per-org\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

## Self-Review (compilata)
**Spec coverage:** sentiment canale (pura+SQL+parità+smoke) → Task 1; ChannelList barra sentiment → Task 2.2; ConversationTypes rimuovi barra → Task 2.3; SentimentOverTime gradiente+tema negativo → Task 2.4; ThemeBubble InfoHint → Task 2.5; copy chiavi → Task 2.6; `ChannelPoint.sentiment` → Task 2.1. Fuori scope (default-model/nuovi grafici) NON in alcun task ✓.

**Placeholder scan:** codice completo per backend e per ogni edit frontend. Nessun "TBD".

**Type consistency:** `channel_breakdown` ritorna `{channel,volume,sentiment:{pos,neu,neg}}` (pura==SQL==`ChannelPoint`); `ChannelList` usa `d.sentiment.{pos,neu,neg}`; `InfoHint({text})` da dashboard-blocks; `extremes.negative.theme`/`positive.theme` già nel tipo `SentimentExtremes`.

**Rischi:** (a) parità: stesse soglie `>0.33`/`<-0.33` su entrambi (pura `_bucket_sentiment` == SQL `case`) → il test la blinda; smoke Postgres per il GROUP BY+case. (b) tsc `noUnusedLocals`: rimuovere `max` da ConversationTypes (Task 2.3). (c) ThemeBubble import path: `@/components/dashboard/InfoHint` (InfoHint vive in dashboard/). (d) ChannelList: `pos+neu+neg||1` evita divisione per zero; barra width da `volume/max` invariata.

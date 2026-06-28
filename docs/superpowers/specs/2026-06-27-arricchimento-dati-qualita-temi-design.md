# Arricchimento dati + qualità temi — Design (ondata "primo taglio")

**Data:** 2026-06-27
**Branch previsto:** `arricchimento-dati-qualita-temi` (off `main`)

## Goal
Sfruttare colonne ad alto valore presenti nei file (Sprinklr/Brandwatch) ma oggi non usate (restano nel `raw`), migliorare la qualità dei temi indotti (escludere spam e ricorrenze promozionali), e aggiungere 2 grafici d'impatto. Tutto nel rispetto dei vincoli del prodotto: **numeri sempre calcolati dal backend, mai inventati dall'LLM**; funzioni pure + **parità pure/SQL**; performante su ~57k righe; LLM provider-agnostico (DeepSeek via OpenRouter in uso).

## Decisioni prese (brainstorming)
1. **Scope**: "primo taglio" — fondamenta dati + qualità temi + 2 pannelli Dashboard + 2 grafici d'impatto. Rimandati: geo/demografia (dato parziale), scatter influencer, reach-nel-tempo, questi grafici nel PPTX, owned-vs-earned.
2. **Spam**: **toggle globale "Escludi spam", default ON**, che filtra TUTTO (volume, sentiment, indici, temi, autori). Disattivabile per vedere i dati grezzi.
3. **Temi a bassa diversità**: **badge "⚠ ricorrenza/promo" + ordinati in fondo + attenuati** (nessuna perdita d'informazione).

## Approccio architetturale
**Promuovere a colonne canoniche + backfill idempotente dal `raw`** (vs calcolo lazy dal JSON). Motivi: query SQL aggregate performanti come l'attuale Dashboard; parità pure/SQL preservata; gli ingest futuri popolano i campi via alias di mapping. Il `raw` è salvato al 100% sui dataset esistenti (9 Brandwatch, 44 Sprinklr) → backfill senza re-upload. La risoluzione del valore nel `raw` usa lo **stesso dizionario di alias** del mapping, così funziona indipendentemente dal tool sorgente (un campo viene popolato se almeno un alias noto è presente nel `raw`).

---

## Componenti

### 1. Data layer — nuovi campi canonici + mapping + backfill
**Modello `Mention`** (`app/models/mention.py`) — nuove colonne nullable:
- `spam: bool | None`
- `influencer_score: float | None`
- `domain: str | None`
- `gender: str | None`

**Schema canonico** (`app/ingest/normalize.py`, `FIELD_TYPES`): aggiungere `spam` (nuovo tag tipo **bool**), `influencer_score` (float), `domain` (str), `gender` (str). Estendere `_coerce` con un ramo **bool** (`true/vero/yes/si/1`→True; `false/falso/no/0`→False; altro→None). Questi campi SONO mappabili (colonne sorgente, non derivate) → entrano nel wizard di mapping, a differenza di `post_type` che è derivato.

**Alias di mapping** (`app/ingest/mapping.py`, dizionario euristico): aggiungere alias Sprinklr/Brandwatch →
- `spam` ← `Spam`
- `influencer_score` ← `SenderInfluencerScore`, `InfluencerScore`
- `domain` ← `Domain`
- `gender` ← `SenderGender`, `Gender`
- (esistenti, migliorare copertura) `channel` ← `SocialNetwork`; `media_type` ← `MediaTypeList`, `Message Type`, `MessageType`; `country` ← `Country`
Gli ingest futuri auto-popolano i campi. Fuzzy/alias seguono il pattern già presente.

**Migrazione Alembic** additiva (down_revision = head corrente): `ADD COLUMN` per i 4 campi (tutti nullable). **Backfill idempotente** in `app/migrations_support.py` (helper puro, testabile su SQLite come il backfill M5.1): per ogni mention con `raw` non nullo, risolve i valori dai `raw` keys via il dizionario alias + i parser di `_coerce`, e popola le colonne dove attualmente NULL. Org-safe (non tocca org_id). down = `DROP COLUMN`.

### 2. Filtro Spam globale
- `AnalyticsFilters` (frontend `api.ts` + query param backend) acquisisce `exclude_spam: bool` (default **true**).
- `_summary_where(...)` (in `sql_summary.py`) e `_fetch_rows(...)` (in `api/analytics.py`) accettano `exclude_spam`; quando true aggiungono la condizione `Mention.spam IS NOT TRUE` (NULL = non-spam → le righe senza flag NON vengono scartate).
- Propagato a tutti i consumer del filtro: `sql_summary`, `sql_indices`, temi (`sample_for_taxonomy`/assegnazione/`theme_mentions`), top autori, wordcloud, conversation types. Le **funzioni pure** equivalenti filtrano `m.get("spam") is not True` per mantenere la **parità**.
- Endpoint: i GET analytics leggono `exclude_spam` dal query string (default true). Frontend: toggle "Escludi spam" nei filtri condivisi (a livello App, accanto a data/canale), default ON.

### 3. Qualità temi
- **near-dedup** in `sample_for_taxonomy` (`app/ai/themes.py`): prima di riempire il campione, normalizza il testo (lowercase, trim, collassa spazi, rimuove URL/menzioni) e tiene **un rappresentante per cluster di testo (quasi) identico**, preservando il conteggio. L'LLM vede varietà, non N copie del promo. Rispetta `exclude_spam`.
- **Prompt più severo** (`_build_prompt`): istruzione esplicita a ignorare claim/frasi promozionali ripetute e a isolare i topic di discussione reale.
- **Flag diversità per tema** — funzione pura (in `app/metrics/insights.py` o `app/ai/themes.py`): per ciascun tema calcola `distinct_texts/volume` e `distinct_authors/volume`. Sotto soglia (default: `distinct_texts/volume < 0.30` **oppure** `distinct_authors/volume < 0.20`, applicato solo a temi con `volume >= 20` per evitare falsi positivi su temi piccoli) → `low_diversity: true` + `diversity_reason`. Aggiunti al payload `Theme`.
- **UI** (`ThemeCard`/`ThemesPanel`): temi `low_diversity` con badge "⚠ ricorrenza/promo", ordinati in fondo, attenuati (opacity ridotta).

### 4. Pannelli Dashboard nuovi (funzioni pure + SQL, parità)
- **Influencer** — `top_influencers(rows, n=10)` (puro) + equivalente SQL: per autore aggrega `influencer_score` (max o media, da decidere in impl: **media** dei suoi post), volume, split sentiment; ordinato per influence desc; autori senza score esclusi dal ranking. Componente `dashboard/TopInfluencers`.
- **Domini & tipo media** — `domain_breakdown(rows, n=10)` + `media_type_breakdown(rows)` (puri) + SQL: top `domain` per volume (`(sconosciuto)` per NULL/empty raggruppato a parte e non in top), split `media_type`. Componente `dashboard/DomainMediaPanel`. Il breakdown canali esistente (`ChannelList`) resta.

### 5. Grafici d'impatto
- **Sentiment wave**: area impilata pos/neu/neg nel tempo. Usa i dati `sentiment_over_time` GIÀ prodotti dal summary → solo nuovo rendering (Recharts `AreaChart` stacked). **Sostituisce** le linee attuali di `SentimentOverTime` (stesso dato, più leggibile).
- **Bubble temi**: scatter volume(x) × sentiment_score(y) × reach_sum(size) — dati già presenti in `Theme`. Nuovo componente `themes/ThemeBubble` (o in Dashboard). Recharts `ScatterChart` con `ZAxis` = reach.

### 6. Testing
- **Backfill**: test SQLite (pattern `test_m5_migration`) — seed mention con `raw` Sprinklr/Brandwatch, esegue l'helper di backfill puro, asserisce colonne popolate + idempotenza (ri-eseguire non cambia).
- **Parità pure/SQL**: nuovi test per `top_influencers`, `domain_breakdown`/`media_type_breakdown`, e per il summary/indici con `exclude_spam` on/off (oracolo = funzioni pure su righe filtrate).
- **Temi**: unit puri per near-dedup (cluster collassati, conteggio preservato) e flag diversità (soglie, esenzione volume<20).
- **Coerce bool**: unit per il nuovo ramo `_coerce` (true/false/yes/no/si/1/0/empty).
- **Frontend**: vitest per i nuovi componenti (TopInfluencers, DomainMediaPanel, ThemeBubble, sentiment wave) + toggle exclude_spam in api.ts; build pulita.

---

## Data flow
Ingest (futuro): file → mapping (alias Sprinklr/BW → campi canonici) → normalize (`_coerce` incl. bool) → Mention con spam/influencer_score/domain/gender popolati. Esistenti: migrazione + backfill dal `raw`. Analytics: filtri condivisi (data/canale/**exclude_spam**) → `_fetch_rows`/`_summary_where` (con `spam IS NOT TRUE`) → funzioni pure / SQL aggregate → payload → Dashboard/temi. Temi: rows filtrate → `sample_for_taxonomy` (near-dedup) → LLM (prompt severo) → tassonomia → assegnazione keyword deterministica → flag diversità → UI.

## Error handling / edge cases
- `spam` NULL (dati non-backfillati o tool senza flag) → trattato come non-spam (`IS NOT TRUE`): `exclude_spam` non scarta righe prive di flag.
- `influencer_score` NULL → autore escluso dal ranking Influencer (non score=0, per non falsare la media).
- `domain` NULL/empty → bucket `(sconosciuto)` separato, fuori dalla top-N.
- near-dedup: conserva un rappresentante + conteggio; non altera i totali di volume (il dedup è solo per il CAMPIONE LLM, non per le aggregazioni).
- flag diversità non applicato a temi `volume < 20` (evita falsi positivi).
- backfill idempotente: popola solo dove NULL; ri-esecuzione no-op.
- parità: ogni nuova aggregazione ha test pure-vs-SQL; il filtro spam è incluso nell'oracolo.

## Scope
**In:** 4 campi canonici + mapping + migrazione/backfill; toggle exclude_spam globale; near-dedup + prompt + flag diversità temi; pannelli Influencer e Domini&media; sentiment wave + bubble temi.
**Rimandato (2ª fase):** geo (Country 14%) / demografia (Gender 22%) come pannelli; scatter influencer; reach-nel-tempo; questi grafici nel PPTX; owned-vs-earned (richiede handle brand per progetto; `CampaignName` è vuoto in questi dati).

## Open questions
Nessuna (scope, spam, diversità risolti in brainstorming).

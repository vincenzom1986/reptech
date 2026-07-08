# Sorgenti JSON (Apify TikTok/LinkedIn) + arricchimento sentiment — Design

**Data:** 2026-07-08
**Branch:** `json-sources-sentiment` (off `main` @56ff28e)
**Contesto:** l'utente scarica dati da Apify (TikTok, LinkedIn) in JSON e vuole caricarli nel tool come i CSV/xlsx Sprinklr/BW; su questi dati il sentiment NON esiste → va calcolato; una volta in `Mention` le visualizzazioni integrano tutto senza altro lavoro. Priorità scelta dall'utente al posto dell'esecuzione C-beta (piano parcheggiato su branch `cbeta-perf`). Trigger sentiment scelto: **bottone manuale** con conteggio. **File REALI analizzati per intero** (in `~/Downloads/Intelligence/`): `dataset_tiktok-scraper_…json` (50 record, actor clockworks) e `dataset_linkedin-profile-posts_…json` (125 record). Findings che vincolano il design:
- **Schema drift NELLO STESSO file**: TikTok ha `searchQuery` in 14 record e `input`+`searchHashtag` negli altri 36; `locationMeta` solo in 12 → il flatten deve fare l'**unione delle chiavi** su tutti i record (chiave assente → null).
- **LinkedIn mischia 2 tipi di record**: `type=post` (100) e `type=comment` (25). Il testo sta in campi DIVERSI e **perfettamente complementari**: `content` solo nei post, `commentary` solo nei commenti (overlap 0); idem le date (`postedAt.date` 100 / `createdAt` 25) e l'autore (`author.*` / `actor.*`). Con la demotion "una colonna per campo" attuale i commenti PERDEREBBERO testo/data/autore → serve l'esenzione a copertura complementare (sotto).
- Campi annidati (`authorMeta.name`, `engagement.likes`), liste di scalari (`mentions`), liste di dict con `name` (`hashtags`, con voci a volte `{"name": ""}`), liste di dict enormi senza `name` (`subtitleLinks`, `slideshowImageLinks`, `document.manifest.*`).
- Nessun campo sentiment in nessuno dei due file; nessuna colonna canale (deducibile dal dominio degli URL, presenti nel 100% dei record: `webVideoUrl` / `linkedinUrl`).

## Obiettivo
Trascinare un file `.json`/`.ndjson` di Apify nella sezione Dati → wizard di mapping già precompilato per TikTok/LinkedIn → conferma → dati in `Mention` (canale dedotto, commenti LinkedIn inclusi con testo/data) → bottone "Calcola sentiment mancante (N post)" → dashboard/temi/indici/brand integrano i nuovi dati. Consegna: deploy + guida test per l'utente.

## Componente A — Ingest JSON/NDJSON

### A1. Riconoscimento (in `_stage_one`, accanto allo sniffing PK/xlsx)
Estensione `.json`/`.ndjson` OPPURE contenuto che (dopo whitespace) inizia con `[` o `{`. Parse: `json.loads` per l'array; se fallisce, riga-per-riga NDJSON (una `json.loads` per riga non vuota). File vuoto/array vuoto → errore leggibile nel wizard (come i formati non riconosciuti oggi). Zip di json: già coperto dal percorso zip esistente (ogni entry ripassa dallo sniffing).

### A2. Flatten (funzione pura, es. `flatten_json_records(records) -> pl.DataFrame`)
- Dict annidati → dot-notation (`authorMeta.name`, `engagement.likes`, `postedAt.date`), ricorsivo.
- **Unione delle chiavi su TUTTI i record** (schema drift): chiave assente in un record → null.
- Liste di scalari → `", ".join(str(x))` (es. `mentions`).
- Liste di dict: se TUTTI gli elementi hanno `name` non-vuoto o la lista contiene solo voci con `name` → join dei `name` non vuoti (es. `hashtags` → "concorsi, adm, …", voci `{"name": ""}` saltate); altrimenti → `json.dumps` compatto (finisce nel `raw`, il mapping la ignora).
- Scalari (bool/int/float/str/null) così come sono (il tag bool di `normalize._coerce` esiste già).
- Il DataFrame risultante percorre la pipeline ESISTENTE invariata: classify, fingerprint (→ template per-actor: il 2° import TikTok è già mappato), `propose_mapping`, wizard, normalize, dedup, bulk insert.

### A3. Alias deterministici (in `FIELD_ALIASES`, lowercase come gli esistenti)
- TikTok (clockworks): `createtimeiso`→published_at, `authormeta.name`→author_handle, `authormeta.nickname`→author_name, `authormeta.fans`→author_followers, `diggcount`→likes, `commentcount`→comments, `sharecount`→shares, `playcount`→views, `webvideourl`→url, `textlanguage`→language.
- LinkedIn (profile-posts): `content`→text, `commentary`→text, `postedat.date`→published_at, `createdat`→published_at, `author.universalname`→author_handle, `author.name`→author_name, `actor.name`→author_name, `engagement.likes`→likes, `engagement.comments`→comments, `engagement.shares`→shares, `linkedinurl`→url, `type`→post_type.
- Quello che gli alias non coprono resta al flusso attuale (fuzzy→gate AI→wizard manuale).

### A4. Esenzione demotion per coperture complementari (fix generico, non LinkedIn-specifico)
In `_demote_duplicate_candidates`: quando 2+ colonne candidano lo STESSO campo, se le loro righe piene sono **complementari** (overlap ≤ 5% delle righe piene della colonna meno coperta, calcolato sul sample) → **multi-mapping mantenuto, nessuna demotion**; il merge avviene già in `normalize_dataframe` grazie allo skip-empty-overwrite esistente (vuoto non sovrascrive pieno). Se l'overlap supera la soglia → demotion attuale invariata (il fix "4 colonne→text" dei template avvelenati resta protetto: lì le coperture si sovrappongono). Vale per `content`+`commentary`→text, `postedat.date`+`createdat`→published_at, `author.name`+`actor.name`→author_name e per qualunque sorgente futura con record eterogenei.

### A5. Canale dal dominio dell'URL (in `normalize`, fallback per-riga)
Se `channel` è vuoto e `url` presente → tabella domini: tiktok.com→TikTok, linkedin.com→LinkedIn, instagram.com→Instagram, facebook.com→Facebook, twitter.com/x.com→Twitter, youtube.com/youtu.be→YouTube, reddit.com→Reddit; dominio non in tabella → resta NULL (conservativo). Deterministico, per-riga, aiuta qualunque sorgente futura.

## Componente B — Arricchimento sentiment (bottone manuale)

- **Modulo** `app/ai/sentiment.py`: `SentimentScorer` Protocol + `LiteLLMSentimentScorer` (batch di ~20 testi numerati per chiamata, troncati a 300 caratteri; prompt IT che chiede SOLO un array JSON di punteggi -1..1 nell'ordine; parsing difensivo: array malformato/lunghezza sbagliata → batch scartato) + `FakeSentimentScorer` per i test + DI `get_sentiment_scorer` (pattern InsightGenerator/PeakSummary). Modello: default org-aware esistente (`complete(model=None, db, org_id)` → `resolve_default_model`); org senza chiavi → `NoProviderConfiguredError` → 409 esistente.
- **Job in background per-progetto** (un solo job alla volta per progetto, thread daemon, stato in-memory): registro `{project_id: {status: running|done|error, total, done, failed}}`. `POST /projects/{id}/sentiment/enrich` → 409 se già running, altrimenti conta le righe target e parte → 202 `{total}`. `GET /projects/{id}/sentiment/enrich/status` → stato corrente (`idle` se nessun job) e SEMPRE `remaining` = conteggio attuale delle righe target (è la fonte dell'"N" del bottone). Righe target: `sentiment IS NULL AND text IS NOT NULL AND spam IS NOT TRUE AND is_duplicate IS NOT TRUE` (non si spende LLM su ciò che i pannelli escludono; spam/duplicati restano NULL = "non classificato").
- Scrittura: UPDATE `Mention.sentiment` a fine batch (commit per batch → progresso reale e ripartenza pulita); batch fallito → righe restano NULL (ritentabili rilanciando il job), `failed += n`.
- **Invalidazione cache (edge documentato: UPDATE non cambia count)**: a fine job (anche parziale) `graph_cache.panels.clear()`, `graph_cache.brand_ids.clear()`, `graph_cache.clear()`. Gli store materializzati temi/brand NON sono toccati (matchano sul testo).
- **Frontend** (sezione Dati / Gestione dati): card "Sentiment" con conteggio righe senza sentiment (dal campo `remaining` dello status), bottone "Calcola sentiment mancante (N)", barra di avanzamento con polling ~2s dello status finché running, esito finale (fatti/falliti). `api.ts`: `startSentimentEnrich`, `getSentimentEnrichStatus`.

## Error handling / edge cases
- JSON malformato → errore per-file nel wizard (il batch continua con gli altri file, pattern warnings esistente). Array con record non-dict → scartati con warning.
- Record LinkedIn `type=comment`: testo/data/autore coperti dal multi-mapping complementare; `author_handle` resta vuoto (il filtro placeholder esistente li esclude già dai pannelli autori). Un post video-only ha `content` null → riga con text NULL (esclusa dai temi come oggi).
- `author.info` LinkedIn ("34,262 followers") NON viene mappato su author_followers (parsing fragile): resta nel raw. TikTok ha `authorMeta.fans` pulito.
- Sentiment job: riavvio del backend a metà → stato in-memory perso, righe già committate salve; il bottone mostra di nuovo il conteggio residuo e si rilancia. Nessuna riga con testo vuoto va all'LLM.
- Costi: solo su click esplicito; conteggio mostrato PRIMA del click; batch scartati non vengono ritentati in loop.

## Testing
- **Flatten** (unit, pura): dot-notation, unione chiavi (drift), liste scalari/dict-con-name/dict-senza-name, voci name vuote, NDJSON, array vuoto.
- **Alias + demotion**: fixture sintetiche DERIVATE dalla struttura dei file reali (3-4 record TikTok + 4 record LinkedIn misti post/commento, testi finti): mapping proposto copre i 5 campi chiave; il caso content/commentary → ENTRAMBE mappate a text (esenzione complementare) e il normalize produce testo pieno per post E commenti; caso sovrapposto (due colonne piene sulle stesse righe) → demotion invariata (pin del comportamento attuale).
- **Canale da URL**: unit su `channel_from_url` + normalize end-to-end (channel vuoto+url tiktok → "TikTok"; channel già pieno → intatto; dominio ignoto → NULL).
- **Sentiment**: Fake via DI (nessuna chiamata reale): job end-to-end su progetto seedato (target count corretto: esclude spam/dup/testo-nullo/già-valorizzati; punteggi scritti; status running→done; 409 su doppio start; batch fallito → failed contati, righe NULL); parsing difensivo del batch LLM (unit su LiteLLMSentimentScorer._parse con array sbagliati); clear cache invocato a fine job (contatore/spy).
- **SMOKE con i FILE REALI** (`~/Downloads/Intelligence/*.json`) prima del deploy: preview → 5 campi chiave ✓ su entrambi; confirm; commenti LinkedIn con testo; canali TikTok/LinkedIn; poi sul progetto live: bottone sentiment su un SOTTOINSIEME piccolo (progetto di prova dedicato) per validare il flusso senza costi inutili. Lezione bw-extract: i fixture sintetici non bastano per i parser.
- Suite intera + smoke Postgres (bulk insert/UPDATE sentiment su PG reale). **NESSUNA migrazione** (nessun cambio schema).

## Scope
**In:** sniffing+parse JSON/NDJSON · flatten puro · alias TikTok/LinkedIn · esenzione demotion complementare · canale-da-URL · modulo sentiment (scorer LiteLLM+Fake, job, 2 endpoint, cache clear) · frontend card Sentiment + api.ts · test + smoke file reali + deploy + guida test utente.
**Fuori (rimandati):** sentiment automatico post-import; scelta modello per il sentiment nella UI; parsing `author.info` LinkedIn; connettori API Apify diretti (sezione "Fonti" futura); `isAd` TikTok → spam (valutare in un'ondata dati); ripresa job dopo riavvio (basta rilanciare).

## Open questions
Nessuna (trigger manuale scelto dall'utente; design approvato; findings dai file reali integrati).

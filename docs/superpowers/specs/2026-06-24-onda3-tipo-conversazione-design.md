# Onda 3 (mini) — Tipo di conversazione (post / reply / repost / news)

**Data:** 2026-06-24
**Branch previsto:** `onda3-tipo-conversazione` (off `main` @ `79233b4`)
**Stato:** design approvato in brainstorm, in attesa di review utente → piano

## 1. Obiettivo e scope

Distinguere ogni mention per **tipo di contenuto** e mostrare la **struttura della conversazione**: quanto è contenuto originale (post) vs conversazione (reply/commenti) vs amplificazione (repost/share) vs editoriale (news/articoli), con **volume + sentiment per tipo**.

Deriva dalla voce di roadmap "engagement-earned post-vs-reply", ridotta di scope: ci si concentra su **volume + sentiment** (ben supportati dai dati), **non** sulle metriche di engagement per tipo (i campi engagement canonici sono per lo più 0 nei dataset attuali; rimandato).

**In scope:**
- Nuova colonna canonica `Mention.post_type` derivata all'ingest.
- Classificatore universale `classify_post_type` (tool-agnostic via alias + token + fuzzy).
- Backfill dei dati esistenti.
- Pannello Dashboard "Tipo di conversazione" (volume + sentiment per tipo).

**Fuori scope (rimandato):**
- Engagement/earned per tipo (richiede prima il mapping di Retweets/Favorites → campi canonici, o dataset con engagement reale).
- Esposizione del tipo nel wizard di mapping (l'euristica è automatica).
- Fallback LLM per tool ignoti (l'MVP è deterministico; `unknown` come graceful).

**Bucket (4 + fallback):** `post` (originale social), `reply` (reply/commento), `repost` (share/retweet), `news` (articolo/editoriale), `unknown` (non classificabile).

## 2. Approccio: colonna canonica derivata all'ingest

Scelto l'approccio **A** (vs derivazione a query-time dal `raw`, che reintrodurrebbe il problema perf D2; vs mapping del tipo nel wizard, più attrito).

- Nuova colonna `Mention.post_type` (Text, nullable). Aggiunta a `FIELD_TYPES` in `app/ingest/normalize.py`.
- In `normalize_dataframe` (che ha già la riga sorgente: ogni record è `{"raw": row, ...canonical}`), dopo il mapping si aggiunge `record["post_type"] = classify_post_type(row, channel=record.get("channel"))`. Fluisce in `**fields` → `Mention(post_type=…)` in `app/api/ingest.py`. Flusso di ingest a due fasi invariato.
- Analytics: `post_type` aggiunto a `_MENTION_COLUMNS` in `_fetch_rows` (cheap, scala — coerente col principio perf D2; **non** tocca `raw` a query-time).

## 3. Classificatore universale `classify_post_type`

Funzione **pura**, deterministica, tool-agnostic (Brandwatch, Sprinklr, Talkwalker, …). Stessa filosofia "alias + fuzzy" del motore di mapping M2 (`app/ingest/mapping.py`): i **nomi-colonna** variano tra tool, ma i **valori** sono quasi universali. Posizione: `app/ingest/classify_post_type.py` (riusa `_match_normalize` e rapidfuzz già nel progetto).

Firma: `classify_post_type(row: dict, channel: str | None = None) -> str`.

**Stage 1 — localizza il segnale di tipo** (nelle chiavi della riga sorgente):
- `TYPE_COLUMN_ALIASES` (normalizzati + fuzzy ≥ soglia): `message type`, `post type`, `content type`, `page type`, `entry type`, `media type`, `status type`, `type`. (Brandwatch *MessageType*, Sprinklr *Message Type/Content Type*, Talkwalker *Page Type* → tutti qui.)
- `PARENT_COLUMN_ALIASES` (segnale strutturale di reply): `parent…id`, `in reply to…`, `reply to id`, `thread parent`, `parent post id`.

**Stage 2 — interpreta il valore** (substring, case-insensitive; **precedenza repost → reply → news → post**):
- repost: `repost, retweet, rt, share, condivisione`
- reply: `reply, comment, commento, risposta, response`
- news: `news, article, articolo, blog, forum, review, press`
- post: `post, update, tweet, status, video, photo, story, original`

**Fallback** (nessun valore-tipo riconosciuto):
1. parent-id non vuoto → `reply`;
2. canale ∈ {WEB, PRINT, WORDPRESS} → `news`;
3. altrimenti → `unknown`.

Alias e token sono **costanti di modulo**, estendibili quando arriva un nuovo tool. Formati che non matchano nemmeno in fuzzy → `unknown` (onesto, non forzato).

## 4. API & modello dati

Nessun nuovo endpoint. `GET /analytics/summary` esteso con `conversation_types` (come `channel_breakdown`/`sentiment_over_time`). Funzione pura `post_type_breakdown(rows)` in `app/metrics/insights.py`, sulle righe filtrate (con `post_type`).

Per ciascun tipo presente (ordine canonico post → reply → repost → news → unknown):
```json
{ "post_type": "reply", "volume": 14161, "share": 0.25,
  "sentiment": { "pos": 1200, "neu": 9000, "neg": 3961 } }
```
`share` = volume tipo / totale mention. Il backend resta **language-agnostic** (ritorna `post_type` + numeri, come gli altri breakdown); le **etichette IT vivono lato frontend** (map `post_type` → label).

## 5. Frontend / UX

Nuovo pannello Dashboard **`ConversationTypes`** in `frontend/src/components/dashboard/` (stile `ChannelList`/`SentimentChart` di D2): per ogni tipo una riga con **etichetta IT + barra volume + quota % + mini-split sentiment** (riuso colori `--pos/--neu/--neg`). Etichette: Post originale / Reply-commento / Repost-share / News-articolo / Altro. Inserito nella griglia Dashboard accanto a "Mention per canale". `api.ts`: interfaccia `ConversationType` + campo `conversation_types` in `AnalyticsSummary`. Nessuna nuova dipendenza.

## 6. Migrazione & backfill

- **Migrazione Alembic** (7ª versione, head `e5f6a7b8c9d0` → nuova): `op.add_column("mentions", sa.Column("post_type", sa.Text(), nullable=True))`.
- **Backfill** nella stessa migrazione: itera le mention esistenti, rilegge `raw` e applica `classify_post_type` (riuso della funzione pura → niente duplicazione della logica in SQL), aggiornando `post_type`. Batch per scala (~57k). Gira automaticamente all'avvio del container (`alembic upgrade head`), così i dati esistenti si classificano senza step manuali.
- Idempotenza: il backfill aggiorna solo righe con `post_type IS NULL`.

## 7. Testing

- **Backend pytest** (cuore, funzioni pure):
  - `classify_post_type`: valori **Brandwatch** (X Reply→reply, X Repost→repost, News→news, X Update→post, Facebook Comment→reply), **Sprinklr-style** (RETWEET→repost, REPLY/COMMENT→reply, TWEET/POST→post, REVIEW→news), match **fuzzy** ("Message Type" ≈ "MessageType"), fallback parent-id→reply, canale WEB→news, e `unknown` (riga senza segnali).
  - `post_type_breakdown`: volumi, quote, split sentiment per tipo; ordine canonico.
  - `normalize_dataframe`: imposta `post_type` sul record.
  - Endpoint `GET /analytics/summary` include `conversation_types`.
- **Frontend vitest**: eventuale helper di formato (etichette/ordine); il pannello è verificato via `npm run build`.
- **e2e Playwright** (manuale, da convenzione): backfill sui 57k → pannello "Tipo di conversazione" popolato (post/reply/repost/news con sentiment).

## 8. Note di metodo / rischi

- **Copertura/`unknown`:** tool o righe senza segnale-tipo restano `unknown`; esposto onestamente come bucket "Altro", non nascosto. Estendere alias/token man mano che si vedono nuovi tool.
- **Repost senza testo:** i repost/retweet spesso non hanno testo originale; restano comunque classificati e contati (il sentiment può essere `unknown` per quelli).
- **`news` vs `post`:** la precedenza colloca prima repost/reply; un articolo classificato "X Update" resterebbe post — accettabile, l'euristica privilegia i segnali espliciti del valore. Il fallback canale→news copre i WEB/PRINT senza tipo.
- **Backfill nella migrazione:** importa `classify_post_type` (app code) in Alembic — accettabile per una data-migration una-tantum; in alternativa uno script idempotente separato (variante minore).

## 9. Riuso esistente (riepilogo)

- `_match_normalize` + rapidfuzz (`app/ingest/mapping.py`) → Stage 1 del classificatore.
- `normalize_dataframe` (`app/ingest/normalize.py`) → punto d'innesto della derivazione.
- `_bucket_sentiment` (`app/metrics/aggregate.py`) → split sentiment per tipo.
- pattern delle funzioni pure di `insights.py` → `post_type_breakdown`.
- `_fetch_rows` + `analytics_summary` (`app/api/analytics.py`) → esposizione cheap.
- colori `--pos/--neu/--neg`, Card/stile pannelli D2 → UI.

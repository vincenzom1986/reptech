# Audit funzionale — Research.Insight

**Data:** 2026-10-23 · **Ambiente:** locale (UI :5200 → backend :8002 → Postgres :5432) · **Progetto:** Test01 (id 50, 77.131 mention, brand ADM)
**Metodo:** giro nel browser integrato + chiamate API cronometrate (`performance.now`) + log del backend + query su Postgres. Sola lettura: nessun dato modificato. Unica eccezione, un progetto di prova "Audit import test" creato e cancellato.

**Legenda:** ✅ funziona · ⚠️ funziona male · ❌ rotto · ⏭️ non provato

> Nota sui tempi: durante il giro il backend si è **riavviato da solo** (18:00 UTC). Il warmer di avvio ha poi occupato CPU e DB per ~20 minuti, quindi alcune misure di quella finestra sono gonfiate e sono segnalate. Le misure "a riposo" sono state ripetute una alla volta.

---

## Dati

| Area | Stato | Prova | Nota |
|---|---|---|---|
| Elenco dataset | ✅ | 200 · 0,12 s | 10 dataset BW visibili |
| Tabella contenuti, pagina 1 | ⚠️ | 200 · 2,9–3,7 s | La query della pagina impiega 2 ms; il resto è il `COUNT(*)` del totale (vedi problema 1) |
| Paginazione (Avanti / ultima pagina) | ⚠️ | 200 · 2,2–3,1 s | Funziona; l'etichetta "51-100 di 77131" cambia prima che arrivino le righe |
| Totale reale (`X-Total-Count`) | ✅ | 77.131 | Coincide con il DB |
| Import file: anteprima | ✅ | 200 · 0,80 s | CSV di 3 righe, 6 colonne mappate con confidenza 1, senza LLM |
| Import file: conferma | ✅ | 200 · 0,26 s | 3/3 righe, sentiment testuale convertito in −1/0/1 |
| Canale normalizzato all'import | ⚠️ | "twitter" vs "TWITTER" | I canali restano nel formato della fonte; in Test01 sono maiuscoli, nel CSV minuscoli |
| Fonti automatiche (lista) | ✅ | 200 · 0,02 s | Nessuna fonte configurata |
| Card Sentiment AI (stato) | ⚠️ | 200 · 2,5–4,0 s | Endpoint di solo stato ma lento |
| Card Stima età / Affina età (stato) | ⚠️ | 200 · 1,7–2,1 s | Idem |
| Calcolo sentiment / Affina età con AI | ⏭️ | — | Non provato (costo LLM) |

## Dashboard

| Area | Stato | Prova | Nota |
|---|---|---|---|
| Primo caricamento (overview + summary lite + indici) | ⚠️ | 200 · ~2,2 s ciascuna | Anche dalla cache: ogni richiesta paga il `COUNT` (problema 1) |
| Summary completo (idratazione temi) | ✅ | 200 · 0,8 s | |
| KPI menzioni / interazioni / sentiment | ✅ | 75.322 · 30.571 | Coerenti col DB (spam e duplicati esclusi) |
| KPI "Reach totale" | ⚠️ | valore 0 | Il reach è assente negli export: lo 0 è fuorviante |
| Formato numeri | ⚠️ | "75322", "6957" vs "72.172" | Separatore delle migliaia applicato solo in alcuni punti |
| Formato date | ⚠️ | "2025-08-14" vs "02/06" | Due formati sulla stessa pagina |
| Indici Visibilità / Reputazionale | ✅ | 24,6 / −25,2 | Con picco e giorno critico spiegati |
| Volume nel tempo + picchi A/B/C | ✅ | | Canale trainante e tema per picco |
| Interazioni nel tempo | ✅ | | |
| "Mostra post del picco" (interazioni) | ⚠️ | 200 · 4,8–11 s | Non preparato dal warmer |
| "Mostra post rappresentativo" (sentiment ▲/▼) | ⚠️ | 200 · 2,9–14,3 s (29,8 s sotto carico) | Idem |
| "Cosa si dice" / "Genera riepilogo" | ⏭️ | — | Non provato (costo LLM) |
| Cosa sta cambiando | ⚠️ | 200 · 1,1–2,3 s (12,5 s con periodo, a freddo) | Senza filtro periodo mostra solo "—" e "Nessuna variazione" |
| Confronto brand tracciati | ⚠️ | 200 · 1,0–2,3 s | Con un solo brand mostra "100% SoV", informazione vuota; la citazione "positiva" è spam di casinò |
| Mention per canale / Tipo conversazione | ✅ | | Nomi canale in maiuscolo grezzo (WEB, TWITTER) |
| Audience: top autori | ⚠️ | 200 · 1,1–2,3 s | In testa "admin" (6.058), "root", "Redazione", "… RSS feed": firme generiche non escluse; colonne reach/interazioni tutte 0 |
| Audience: influencer | ✅ | | Classifica sensata (larepubblica, skytg24, fanpage) |
| Audience: domini | ⚠️ | | Primo dominio `equip.gtmarine.ru` (3.027), probabile spam non filtrato |
| Audience: paese / genere / età | ✅ | | Genere nascosto (3% copertura), come da regola 15% |
| Word cloud | ✅ | 200 · 1,0–5,6 s | |
| Entità ricorrenti | ✅ | 200 · 0,9–5,6 s | |
| Impostazioni indici (apertura) | ✅ | 200 · 0,01–2,3 s | Salvataggio non provato (modificherebbe la config) |
| Filtro periodo | ✅ | febbraio 2026 → 3.055 menzioni · 3,7 s | |
| Filtro canale | ⚠️ | FACEBOOK 5,2 s a freddo, 1,9 s ripetuto | La ripetizione dovrebbe essere ~0,02 s (problema 1) |
| Filtro brand ADM (UI) | ✅ | 51.727 menzioni · 2,3 s | |
| Toggle spam / duplicati | ✅ | 77.131 con entrambi spenti · 1,3 s | |
| Brand inesistente | ✅ | 422 "Brand non configurato" | Errore chiaro |

## Temi

| Area | Stato | Prova | Nota |
|---|---|---|---|
| Elenco temi | ⚠️ | 200 · 0,9–5,7 s | Si apre; 13 temi, 96% classificate |
| Qualità dei temi | ⚠️ | | "Tecnologia e IA" copre 65.758 su 75.322 (87%); quasi tutti i temi con "⚠ ricorrenza/promo" |
| Grafico volume × sentiment × reach | ⚠️ | | Reach sempre 0: una dimensione del grafico è vuota |
| Rete dei temi | ✅ | 200 · 0,7–3,4 s | 15 nodi; "96,6% delle discussioni tocca più temi" conferma la sovrapposizione |
| "Mostra conversazioni" di un tema | ❌ | 200 · **60,5 s** | Per un minuto la card resta sullo scheletro di caricamento; inutilizzabile in pratica |
| Aggiorna temi | ⏭️ | — | Non provato (costo LLM) |

## Chiedi ai dati

| Area | Stato | Prova | Nota |
|---|---|---|---|
| Pagina, campo domanda, domande d'esempio | ✅ | | |
| Selettore modello | ✅ | | Mostra solo i modelli del provider configurato (OpenRouter) + "Altro…" |
| Invio domanda | ⏭️ | — | Non provato (costo LLM) |

## Report

| Area | Stato | Prova | Nota |
|---|---|---|---|
| Pagina e filtri | ⚠️ | | Manca il filtro **Brand** presente in Dashboard |
| Insight AI "Genera" | ⏭️ | — | Non provato (costo LLM) |
| Export CSV | ✅ | 200 · primo byte 0,28 s | Intestazioni corrette |
| Export XLSX | ✅ | 200 · primo byte 1,5 s | File Excel valido |
| Export PPTX | ✅ | 200 · 5,3 s · 91 KB | Su un mese |

## Impostazioni e account

| Area | Stato | Prova | Nota |
|---|---|---|---|
| Connessione Brandwatch | ✅ | | "Connesso" |
| Membri / inviti | ⚠️ | 200 · 0,05 s | Invito di prova a `uxaudit-test@example.com` in sospeso da luglio |
| Chiavi LLM | ✅ | 200 | Solo OpenRouter configurato |
| Crea progetto | ✅ | 200 | Verificato nel debugging di oggi |
| Rinomina progetto (annullata) | ✅ | | Testo digitabile, × annulla, nome invariato |
| Progetti duplicati | ⚠️ | | Due progetti "Brandwatch" (id 91, 92) |
| Login / sessione | ✅ | `/auth/me` 200 | |

## RepTech

| Area | Stato | Prova | Nota |
|---|---|---|---|
| Tutte le sezioni RepTech | ⏭️ | — | **RepTech non testabile: nessun progetto reptech** sul DB |

## Infrastruttura

| Area | Stato | Prova | Nota |
|---|---|---|---|
| Errori 500 | ✅ | 0 nell'ultima ora | Solo l'avviso innocuo passlib/bcrypt all'avvio |
| Stabilità backend | ❌ | `RestartCount=1` alle 18:00 UTC | Riavvio spontaneo; log precedenti persi, causa non determinabile |
| Memoria backend | ⚠️ | 2,0 GB su 2,84 GB disponibili a Docker | Poco margine per export e warmer in parallelo |
| Warmer di avvio | ⚠️ | ~20 min di CPU 60–100% | Durante il warm le richieste utente rallentano fino a 10× |

---

## Top 5 problemi (per gravità)

1. **Ogni richiesta paga 1,5–2,5 s di `COUNT(*)`, anche dalla cache.** Causa: la tabella `mentions` non è mai stata sottoposta a VACUUM (22.071 righe morte, `last_autovacuum` vuoto), quindi Postgres non può contare dal solo indice e legge la tabella. La chiave della cache (`data_ver = count`) e la paginazione Dati fanno questo conteggio a ogni chiamata.
   *Riprodurre:* `select count(id) from mentions where project_id=50;` con `\timing` → 1,5–2,5 s; aprire due volte la Dashboard → ~2,2 s anche la seconda volta.
   *Correzione suggerita:* `VACUUM ANALYZE mentions` e una versione dei dati più economica del conteggio (es. contatore per progetto aggiornato all'import).

2. **"Mostra conversazioni" di un tema impiega fino a 60 s.** *Riprodurre:* Temi → "Mostra conversazioni" su "Tasse e dazi" o "Operazioni internazionali" → la card resta sullo scheletro; `GET /themes/operazioni-internazionali/mentions` = 60,5 s (sotto carico del warmer).

3. **Il backend si è riavviato da solo e il warmer di avvio blocca l'app per ~20 minuti.** *Riprodurre:* `docker inspect researchinsight-backend-1` → `RestartCount=1`; subito dopo, una query del warmer resta attiva per 18 minuti (`pg_stat_activity`) e i pannelli passano da 2 s a 10–30 s. Con 2 GB usati su 2,84 GB c'è il sospetto della memoria, non confermato.

4. **Le classifiche sono inquinate da autori generici e spam.** *Riprodurre:* Dashboard → Audience → Top autori: primi "admin", "root", "Redazione", "… RSS feed"; Domini: primo `equip.gtmarine.ru`; Confronto brand: citazione "positiva" di un casinò. La lista `_PLACEHOLDER_HANDLES` non include le firme dei CMS.

5. **Temi troppo larghi per un dataset di news.** *Riprodurre:* Temi → "Tecnologia e intelligenza artificiale" = 65.758 menzioni (87%); rete dei temi "96,6% tocca più temi". I temi non distinguono le conversazioni e quasi tutti hanno il bollino promo.

**Da valutare se togliere o nascondere (dati sempre vuoti su questi export):** KPI "Reach totale", dimensione reach del grafico a bolle, colonne reach/interazioni dei Top autori, "Confronto brand" con un solo brand, "Cosa sta cambiando" senza filtro periodo.

---

## Stato al 2026-10-24

| Problema | Stato | Nota |
|---|---|---|
| Riavvio spontaneo del backend (❌ Stabilità) | ⏳ causa individuata | Memoria esaurita: VM Docker da 3 GB, backend ~2 GB, stack `reptech-*` in parallelo; `docker inspect` non lo segna; successo di nuovo (2 volte) rigenerando i temi con 2,8 GB; con 3,6 GB la rigenerazione è passata (picco 2,87 GB). Consigliati 6 GB |
| Reach assente negli export | ✅ mitigato | L'indice di Visibilità ridistribuisce il peso della reach sotto il 15% di copertura e lo dichiara nella card; dalle API Brandwatch la reach ora arriva (49% sul progetto 91) |
| Creazione progetto (bug della sessione) | ✅ risolto | Colonna `projects.kind` ripristinata + focus del dialog |
| Test Brandwatch falliti su Postgres | ✅ risolto | Utente di test persistito; suite 904/902 tutta verde |
| Conteggio mention a ogni richiesta (1,5–2,5 s), VACUUM | ✅ risolto | VACUUM + autovacuum al 2% sulla tabella, `shm_size: 256m` (con 64 MB il VACUUM falliva); il COUNT è a ~11 ms: il tempo visto era contesa col precalcolo, nessuna modifica al codice |
| "Mostra conversazioni" di un tema 60 s | ✅ risolto | Store `mention_theme` + indice parziale: < 1 s a freddo, ~0,2 s a caldo |
| Classifiche sporcate da firme CMS e spam | ✅ risolto | Firme di sistema e domini spam esclusi da autori, domini, esempi brand, top post e post dei picchi (dati intatti) |
| Temi troppo larghi | ✅ | La keyword "AI" coincideva con la preposizione "ai" (69% dei testi): le keyword generiche/brand/corte vengono scartate; rigenerazione su Test01 eseguita (274 s, picco RAM 2,87 GB con Docker a 3,6 GB): tema maggiore 87%→68%, badge promo 10/12→1/8, 8 temi |
| Fonte del dataset non salvata (`source_tool` sempre vuoto) | ✅ risolto | Riconosciuta dalle intestazioni e salvata; i dataset esistenti sono 30 Sprinklr, 8 Apify, 2 Brandwatch (i "ConversationStreamDistribution" sono Sprinklr) |

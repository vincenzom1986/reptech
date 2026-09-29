# RepTech MVP — piano ondata 4 (Vista annuale + fonti automatiche)

Spec: `docs/superpowers/specs/2026-09-24-reptech-mvp-design.md` §4 (ondata 4). Branch
`claude/relaxed-mendel-1myn3z`, PR vincenzom1986/research-insight#1.

Requisiti coperti: RF-WEB-DASH-VIS-OBB-001…004 (vista annuale), RF-DIZ-OBB-001 campi f–k su più
anni, raccolta continua da fonti conformi (decisione 5 del brainstorming: import file + interfaccia
`Source` con un primo connettore).

## Task

1. **Statistiche pluriennali** — `statistiche` del Dizionario Enti accetta sia i valori di un anno
   (anno di riferimento del file) sia un oggetto per anno (`{"2023": {...}, "2024": {...}}`), così
   la Banca può fornire lo storico dei 3 anni richiesto dal confronto.
2. **Indicatori annuali** (`reptech/annual.py`, puri) — per anno ed ente: post e interlocuzioni,
   rapporti, reclami, esposti, ricorsi ABF, finanziamenti, raccolta, tutto anche per 100.000
   rapporti; mediane tra enti (numeri puri e scalati); ottile di posizionamento sulle
   interlocuzioni per 100.000 rapporti (1 = meno interlocuzioni, 8 = più); correlazione di rango
   (Spearman) tra interlocuzioni e reclami/esposti/ricorsi; anno scelto + 2 precedenti.
   Endpoint `GET reptech/annual?year=` con i filtri ammessi dalla vista (ente, categoria, fonte,
   lingua; niente topic/sentiment).
3. **Frontend Vista annuale** — sezione dedicata: raffronto post/interlocuzioni/rapporti per ente,
   mediane, conflittualità per 100.000 rapporti, confronto interlocuzioni vs reclami/esposti/ricorsi
   (tabelle + grafici a dispersione), ottili, confronto con i due anni precedenti.
4. **Fonti automatiche** (`app/ingest/sources/`) — interfaccia `Source` (fetch → record canonici),
   connettori RSS/Atom (feed pubblici delle testate, parser stdlib) e GDELT DOC 2.0 (metadati
   degli articoli: titolo, link, testata, data — nessun testo integrale). Tabella `data_source`
   (tipo, configurazione, intervallo, ultimo esito); `run_source` crea un dataset, deduplica per
   id/URL, inserisce le mention e richiama gli stessi passaggi post-import del caricamento file
   (duplicati, temi, brand, metrics_daily, warmer, arricchimento RepTech). Scheduler in background
   opzionale (`SOURCES_SCHEDULER_ENABLED`), esecuzione manuale dall'interfaccia. Sezione "Fonti
   automatiche" in Dati (solo admin).
5. **Smoke** — Postgres con dati dimostrativi pluriennali; feed RSS servito in locale.

Criteri: test SQLite e Postgres verdi, `kind=listening` invariato, nuove tabelle in
`delete_project_cascade`, migrazione su DB vergine, smoke con dati realistici.

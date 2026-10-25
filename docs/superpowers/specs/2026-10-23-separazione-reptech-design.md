# Separazione di RepTech da Research.Insight — design

Data: 2026-10-23 · Stato: da approvare

## 1. Obiettivo

Il lavoro su Research.Insight (il tool di social listening in evoluzione) non
deve più poter sovrascrivere o rompere RepTech (il prodotto per la gara Banca
d'Italia G001/26). I due prodotti diventano **due progetti indipendenti**:
codice, dati e app accesa separati. Nessuna sincronizzazione automatica tra i
due: una correzione fatta in uno si porta a mano nell'altro, se serve
(decisione dell'utente: "due vite separate").

**Criteri di successo**
- Esiste un repo GitHub privato `vincenzom1986/reptech` con la storia completa
  fino alla fusione della PR #3.
- RepTech gira sul Mac con container, volume dati e porte propri, e i suoi test
  passano.
- Research.Insight su :5200 / :8002 / :5432 resta identico a prima del Tempo 1.

## 2. Perché adesso (evidenza)

- RepTech e Research.Insight condividono 25 file (auth, ingest, modello
  `Project`, `Sidebar`, `App.tsx`, `main.py`, `config.py`…).
- Collisione già avvenuta: la migrazione Brandwatch ha riusato l'id
  `p6f7a8b9c0d1` di `project_kind` (RepTech). Alembic ha eseguito solo una delle
  due → nel DB live di Research.Insight **manca la colonna `projects.kind`**,
  mentre le altre tabelle RepTech esistono. Il commit `03f475e` ha rinominato
  l'id, ma il DB live non ha recuperato la colonna.
- Il restyling della sidebar (`631a77d`) ha toccato un file usato da RepTech.

## 3. Punto di partenza

Commit `fe825e0` = merge della PR #3 (2026-09-30), su `main`. Contiene:
RepTech MVP ondate 1–8, tono, conservazione dati, test e2e giornaliero, motore
RDI `ml/reptech_ml/`. **Non** contiene: connettore Brandwatch, restyle
VeraLab, fix migrazione duplicata (30 commit successivi di `main`, che restano
solo in Research.Insight). Alla catena di migrazioni di `fe825e0` manca la
migrazione Brandwatch → **nessun id duplicato** nel nuovo repo. Testa della
catena: `z6d7e8f9a0b1`.

## 4. Tempo 1 — RepTech al sicuro

1. **Copia locale con storia.** `git clone` del repo locale in
   `~/AppAI/RepTech`; `main` riportato a `fe825e0`; rimozione del remote
   `origin` che punta a research-insight (così un push non può finire nel repo
   sbagliato); cancellazione dei branch copiati che non servono.
2. **Primo commit "RepTech standalone"** nel nuovo repo:
   - `docker-compose.yml`: nome progetto `reptech` (`name: reptech`), porte
     `5434:5432` (db), `8003:8000` (backend), `5300:80` (frontend),
     `BRAND_NAME` di default `RepTech`. Le porte vanno cambiate nel file base
     perché Docker Compose **somma** le porte degli override invece di
     sostituirle.
   - `CLAUDE.md` / `AGENTS.md` / `README.md`: descrivono solo RepTech e dicono
     che il progetto è separato da Research.Insight.
   - Nessun segreto nei file: il compose locale con le credenziali admin
     (`docker-compose.local*.yml`) resta gitignorato e va creato a mano.
3. **Repo GitHub.** `gh repo create vincenzom1986/reptech --private` e push di
   `main` (unica operazione verso l'esterno del Tempo 1).
4. **Database nuovo.** Volume `reptech_pgdata` vuoto; `alembic upgrade head`
   all'avvio del backend applica l'intera catena in ordine. Nessun dato da
   traslocare: il DB live di Research.Insight non contiene progetti RepTech
   (non ha neppure la colonna `kind`). Dati demo con
   `python -m reptech_ml.demo_seed --url http://localhost:8003 … --reset`
   (password da `REPTECH_DEMO_PASSWORD`, mai in riga di comando).
5. **CI.** `ci.yml` (backend su Postgres + frontend + ml) viaggia col codice e
   gira sul nuovo repo al primo push. `e2e-daily.yml` richiede i secrets
   `E2E_URL/E2E_EMAIL/E2E_PASSWORD/E2E_PROJECT`, che **non** vengono copiati:
   finché l'utente non li inserisce nel nuovo repo il job si **salta da solo**
   con un avviso "Test E2E non configurato" (comportamento già previsto dal
   workflow, non un errore).
6. **Verifica.**
   - suite backend (SQLite) + vitest + build frontend nel nuovo repo;
   - suite backend su un Postgres usa-e-getta (mai il DB reale);
   - app su :5300 → login → progetto demo → Home/Social/News/Report senza
     errori;
   - Research.Insight: `/ready` su :8002 = 200 e :5200 risponde come prima;
   - CI del nuovo repo verde (`e2e-daily` saltato finché mancano i secrets).

## 5. Tempo 2 — Research.Insight si alleggerisce (dopo, con nuovo via)

Su un branch a parte di research-insight, con piano e review propri:

7. Rimozione del codice solo-RepTech: `backend/app/reptech/`, API
   `reptech_*`, `frontend/src/components/reptech/`, `ml/reptech_ml/`,
   `docs/reptech/`, test `test_reptech_*`, `e2e-daily.yml`.
8. Rimozione dei "ponti" nei 25 file condivisi (selettore tipo progetto,
   voci sidebar, help, field rules, conservazione dati, ecc.), valutando
   caso per caso le funzioni generiche nate con RepTech che servono anche a
   Research.Insight (es. fonti RSS/GDELT, registro di sicurezza, help online,
   conservazione dati, `BRAND_NAME`): **si tengono** se utili al listening.
9. Tabelle RepTech nel DB live: **restano, inutilizzate**. Nessuna migrazione
   distruttiva (cancellare dati è irreversibile; lasciarle costa zero).
10. Difetto `projects.kind`: si sceglie nel Tempo 2 tra (a) togliere `kind`
    dal modello, (b) migrazione di riparazione idempotente
    (`ADD COLUMN IF NOT EXISTS`).
11. Verifica: suite completa SQLite + Postgres, smoke sull'app live.

## 6. Fuori perimetro

- Nessuna sincronizzazione automatica tra i due repo.
- Nessun push su `research-insight` e nessun commit senza via dell'utente.
- Nessuna cancellazione di dati, in nessuno dei due database.
- Backup, server di produzione (Aruba) e dominio per RepTech: non toccati.

## 7. Rischi

| Rischio | Mitigazione |
|---|---|
| Push accidentale nel repo sbagliato | `origin` rimosso prima di creare il nuovo remote |
| Conflitto di porte/volumi | `name: reptech` + porte nel compose base; controllo `lsof` prima dell'avvio |
| Test RepTech che dipendevano dal DB live | Il nuovo DB nasce da zero; suite + demo seed lo esercitano |
| Correzioni future da portare a mano | Accettato per scelta ("due vite separate") |
| Tempo 2 toglie una funzione generica usata dal listening | Valutazione caso per caso, suite completa, smoke live |

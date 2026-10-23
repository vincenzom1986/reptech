# RepTech MVP — piano ondata 5 (esito delle interlocuzioni + reportistica)

Spec: `docs/superpowers/specs/2026-09-24-reptech-mvp-design.md`. Branch `claude/relaxed-mendel-1myn3z`,
PR vincenzom1986/research-insight#1.

Chiude i due requisiti obbligatori rimasti scoperti dopo l'ondata 4:
- RF-WEB-DASH-SOC-OBB-009 (secondo punto): quota di interlocuzioni con esito positivo sul totale di
  quelle che hanno ricevuto risposta, con i tempi medi di risoluzione;
- RF-WEB-DASH-GEN-OBB-004: report annuale per ente, report tematici, report periodici, elenco degli
  enti ordinato per interlocuzioni e articoli negativi; esportazione XLSX, PDF (modello concordato con
  la Banca) e CSV a scelta.

## Task

1. **Regole di esito** (`reptech/core/outcome.py`, pure): parole di risoluzione/ringraziamento,
   negazioni con precedenza ("non è stato ancora risolto"), passaggio in privato (DM, messaggio
   privato, e-mail, numero verde); per l'ente conta solo la conferma di risoluzione.
2. **Rilevamento** (`interlocutions.detect_outcomes`, puro): per ogni interlocuzione con risposta, il
   primo segnale decisivo entro 14 giorni dalla risposta tra i contenuti collegati allo scambio
   (post dell'utente in risposta alla risposta / stesso thread / stesso ente e canale; post dell'ente
   che citano l'utente). La reiterazione conta come esito negativo. Senza seguito: "in privato" se la
   risposta sposta la conversazione, altrimenti "non determinato". Colonne `interlocution.outcome`,
   `outcome_mention_id`, `outcome_at`, `resolution_minutes` (apertura → esito positivo),
   `private_handoff` (migrazione `v2f3a4b5c6d7`).
3. **Indicatori**: `analytics.outcome_stats` (Social, scheda Enti, file indicatori social del flusso
   di interscambio) + lettore contenuti con esito e testo del seguito.
4. **Report** (`reptech/reports.py`): struttura neutra `Report`/`Section` (indicatori chiave, tabelle,
   note) con gli stessi calcoli della dashboard; resa XLSX (foglio indice + un foglio per sezione),
   CSV (blocchi per sezione, UTF-8 con BOM, ";") e PDF (reportlab, A4 orizzontale, modello da
   `REPTECH_REPORT_TEMPLATE`). Endpoint `GET reptech/reports/{ente|tematico|periodico|classifica}`.
5. **Frontend**: sezione "Report" per tutti gli utenti RepTech + bottoni sul dettaglio ente; KPI ed
   esiti in Social.
6. **Smoke** Postgres con dati dimostrativi che includono i seguiti delle risposte.

Criteri: test SQLite e Postgres verdi, migrazione su DB vergine (su/giù/su), PDF controllati a vista.

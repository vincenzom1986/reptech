# Requisiti non funzionali

Come il sistema deve comportarsi: velocità, sicurezza, affidabilità, manutenzione, accessibilità, privacy. I valori "misurato" vengono dal dataset Test01 (77.000 mention) sull'ambiente locale.

---

## RNF-PERF — Prestazioni

| ID | Requisito | Valore misurato |
|---|---|---|
| RNF-PERF-01 | Seconda apertura della dashboard < 0,1 s per tutti i pannelli | ~0,07 s |
| RNF-PERF-02 | Primo paint < 2 s a cache calda; pannelli costosi caricati su richiesta | Overview 1,7–6,5 s a freddo, sotto il secondo a caldo |
| RNF-PERF-03 | Anteprima import di 10 file da 22 MB in < 25 s | 19,4 s |
| RNF-PERF-04 | Conferma import di ~5.000 righe in < 10 s | 5,7 s |
| RNF-PERF-05 | Export CSV: primo byte in < 1 s | ~0,01–0,6 s |
| RNF-PERF-06 | Export XLSX con memoria costante | 1,4 MB su 30k righe (prima 224 MB) |
| RNF-PERF-07 | Cambio brand sotto il secondo dopo il precalcolo in background | 0,13–0,61 s |
| RNF-PERF-08 | Nessuna feature nuova deve rallentare il primo paint | Regola di progetto |
| RNF-PERF-09 | "Mostra conversazioni" di un tema sotto il secondo | 0,98 s a freddo, ~0,2 s a caldo (era 56,9 s): store `mention_theme` + indice parziale sulle mention attive (conteggio 395→25 ms) |

**Limiti noti:** precalcolo completo 6–19 minuti su 77k (lavoro sul testo); pagina Temi alla prima visita ~42 s; export completo 77k ~1–1,5 minuti; il conteggio delle mention costava fino a 60 ms per righe morte mai ripulite (autovacuum ora al 2% sulla tabella, ~11 ms); i 1,5–2,5 s visti dall'audit erano contesa col precalcolo dopo un riavvio.

## RNF-SEC — Sicurezza

| ID | Requisito |
|---|---|
| RNF-SEC-01 | Isolamento tra organizzazioni: ogni endpoint di progetto passa da un unico controllo; risorse di altre organizzazioni rispondono 404 |
| RNF-SEC-02 | Password con bcrypt; login a tempo costante e stesso messaggio per email inesistente, password errata o account bloccato |
| RNF-SEC-03 | Sessioni lato server: token opaco salvato come SHA-256, cookie httpOnly, SameSite=Lax, Secure in produzione |
| RNF-SEC-04 | Chiavi LLM cifrate per organizzazione; mai in log, risposte o commit |
| RNF-SEC-05 | In produzione l'avvio fallisce se mancano `APP_ENCRYPTION_KEY` o `SMTP_HOST`; link di sviluppo disattivati |
| RNF-SEC-06 | Errori 500 senza stack trace: al client solo messaggio e `request_id` |
| RNF-SEC-07 | Fonti automatiche: blocco di host privati, loopback e link-local (SSRF); risposta massima 5 MB |
| RNF-SEC-08 | Registro di sicurezza RepTech a catena di hash, non modificabile (trigger Postgres) |

## RNF-AFF — Affidabilità

| ID | Requisito |
|---|---|
| RNF-AFF-01 | Suite di test backend completa anche su Postgres reale in CI a ogni push e pull request (al 2026-10-24: 936 test su SQLite, 934 su Postgres, 149 frontend, tutti verdi) |
| RNF-AFF-02 | Migrazioni additive, con identificativo univoco, provate su database vuoto in CI; un backfill dentro una migrazione lavora a blocchi (keyset ≤ 1.000 righe), mai con tutta la tabella in memoria |
| RNF-AFF-07 | I test usano un utente persistito nel database, così ogni endpoint che collega dati a un utente è verificato anche con le chiavi esterne di Postgres |
| RNF-AFF-08 | L'ambiente locale deve avere memoria sufficiente: con una VM Docker da 3 GB il backend (~2 GB) viene chiuso senza errori nei log (successo due volte durante una rigenerazione dei temi su 77k mention); consigliati almeno 6 GB |
| RNF-AFF-03 | Cache invalidata da sola a ogni import, rigenerazione temi o modifica di configurazione |
| RNF-AFF-04 | Job in background (sentiment, età, RepTech) con stato visibile; un lotto fallito non ferma il job |
| RNF-AFF-05 | `/health` (processo vivo) distinto da `/ready` (database raggiungibile, 503 se no) |
| RNF-AFF-06 | Container con `restart: unless-stopped`; mai `docker compose down -v` sul database reale |

## RNF-MAN — Manutenibilità

| ID | Requisito |
|---|---|
| RNF-MAN-01 | Ogni analisi ha una versione Python pura e una SQL con risultato identico, verificato da test di parità |
| RNF-MAN-02 | Livello LLM provider-agnostico (LiteLLM): cambiare provider non richiede modifiche al codice |
| RNF-MAN-03 | Nessuna chiamata LLM reale nei test: generatori Fake iniettati |
| RNF-MAN-04 | Logica condivisa in un solo punto (es. `peak_detail`, `_iter_rows`) |
| RNF-MAN-05 | Log JSON in produzione con `X-Request-ID` su ogni richiesta |
| RNF-MAN-06 | Codice, nomi e commit in inglese; interfaccia e documentazione in italiano |
| RNF-MAN-08 | Le dipendenze di solo test stanno in `requirements-dev.txt`: l'immagine di produzione non contiene `pytest`; le password usano `bcrypt` direttamente (formato `$2b$`), senza librerie non mantenute |
| RNF-MAN-07 | Gli aggiustamenti automatici degli indici (es. ridistribuzione del peso reach) sono dichiarati nella risposta API (`visibility.adjustment`) e nell'interfaccia, mai silenziosi |

## RNF-USA — Usabilità e accessibilità

| ID | Requisito |
|---|---|
| RNF-USA-01 | Nessuna violazione WCAG 2.1 A/AA rilevata da axe-core (Chromium) |
| RNF-USA-02 | Tema chiaro e scuro tramite token CSS |
| RNF-USA-03 | Interfaccia e messaggi d'errore in italiano |
| RNF-USA-04 | Pannelli pesanti su richiesta con skeleton di caricamento |
| RNF-USA-05 | Ogni grafico RepTech ha un'alternativa testuale per lettori di schermo |
| RNF-USA-06 | Aiuto in linea modificabile dagli amministratori |

**Da verificare:** JAWS, Firefox ed Edge non ancora provati; PDF non ancora accessibili (tagged).

## RNF-PRIV — Privacy e conformità

| ID | Requisito |
|---|---|
| RNF-PRIV-01 | Età e genere mostrati come stime di gruppo, mai come dato certo della persona |
| RNF-PRIV-02 | Autori pseudonimizzati con HMAC nei dataset di addestramento |
| RNF-PRIV-03 | Conservazione dei dati configurabile per progetto, con cancellazione automatica e registrata |
| RNF-PRIV-04 | Banner di accesso configurabile con versione accettata registrata |
| RNF-PRIV-05 | Nessuno scraping proprietario dei social: solo export dell'utente e fonti conformi |

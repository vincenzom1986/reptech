# RepTech MVP — Ondata 8: indicatori social mancanti, registro di sicurezza, banner di accesso

Obiettivo: chiudere gli ultimi requisiti OBBLIGATORI verificabili al collaudo lato software emersi dal
riscontro puntuale di tutti i 142 ID del capitolato con il codice.

| Requisito | Lacuna | Intervento |
|---|---|---|
| RF-SOCIAL-OBB-014 | 2 indicatori su 5 per i post degli enti | + risposte a post di utenti privati, repost esclusi, citazioni @ di un utente; «inviati a utenti specifici» = risposta (parent o abbinata) o citazione @ |
| RF-SOCIAL-OBB-015 | mancava «post dello stesso utente verso uno o più enti» | `authors`: utenti distinti, con più post, verso più enti, post medi, i più attivi (post e interlocuzioni) |
| RF-SOCIAL-OBB-012/013 | topic e repost/like senza evidenza degli utenti privati | `topics_private`, `popularity.{explicit,implicit}_private`, `popularity.private` |
| RNF-SEC-OBB-010/011/012 | nessun registro di sicurezza, nessun blocco account | registro in sola aggiunta con catena di impronte, trigger Postgres, blocco dopo N tentativi, allarmi, consultazione/CSV |
| RNF-PRIV-OBB-003 | nessun banner nella pagina di accesso | banner configurabile per installazione, con accettazione esplicita facoltativa registrata |

## Passi

1. **Flag dei post degli enti nello stadio A** (`enrich.entity_post_flags`, ricalcolati su tutto lo
   storico a ogni esecuzione): repost (tipo di post o prefisso «RT @»), citazione @ di un utente che
   non è un account di un ente (e-mail escluse; il «RT @fonte» non conta). Colonne
   `mention_enrichment.is_repost/mentions_user`.
2. **Risposte a utenti privati** (`analytics.entity_replies_to_private`): post padre (per id) di un
   utente privato oppure risposta abbinata a un'interlocuzione di un utente privato; senza DB si usa
   solo l'abbinamento (fallback puro).
3. **Aggregati** in `analytics.social` + colonne nuove nel file mensile degli indicatori (18) +
   report ente/periodico + pannelli Social (`SocialExtras.tsx`: post degli enti, repost/like per tipo
   di menzione con utenti privati, topic «Tutti / Solo utenti privati», utenti che scrivono agli enti).
   Il generatore sintetico aggiunge repost degli enti e utenti verso più enti con un generatore
   casuale SEPARATO (i numeri già documentati non cambiano).
4. **Registro di sicurezza**: tabella `audit_event` (nessuna FK: sopravvive alla cancellazione di
   utenti), `app/security/audit.py` (`record` con commit immediato + riga nel log applicativo per il
   SIEM, catena `prev_hash → hash` SHA-256 serializzata con advisory lock su Postgres,
   `verify_chain`, `alerts`). Eventi: accessi riusciti/falliti (anche e-mail sconosciute), blocchi,
   uscite, registrazione, invito accettato, reimpostazione password, accessi negati per ruolo (403)
   e a progetti di altre organizzazioni (404 verso l'utente, tentativo nel registro), inviti, ruoli,
   rimozione utenti, chiavi LLM, configurazione indici, help, controlli sui campi, dizionari, modello
   attivato, fonti, progetti creati/eliminati, esportazione del registro. IP e request id da
   ContextVar valorizzate dal middleware. Trigger Postgres che rifiuta UPDATE/DELETE.
5. **Blocco account**: `users.failed_logins/locked_until`, dopo `LOGIN_MAX_ATTEMPTS` errori
   consecutivi blocco per `LOGIN_LOCK_MINUTES`; stesso messaggio per credenziali errate, utente
   inesistente e account bloccato (nessuna enumerazione); la reimpostazione della password sblocca.
6. **API** `/audit/events` (filtri, X-Total-Count), `/audit/events.csv`, `/audit/verify`,
   `/audit/alerts`, `/audit/event-types` — solo Supervisor, sola lettura. Tab «Registro di
   sicurezza» in Configurazione.
7. **Banner** `GET /login-notice` pubblico; `LOGIN_NOTICE_*`; con accettazione obbligatoria il login
   senza la versione corrente del testo → 422; versione salvata nell'evento di accesso. Lo script
   demo richiede `--accept-notice` (non accetta condizioni al posto di nessuno).
8. **Italiano**: messaggi di auth/orgs/progetti tradotti.
9. **Verifica**: suite SQLite + Postgres, migrazione `y5c6d7e8f9a0` su DB vergine
   (upgrade/downgrade/upgrade) + prova del trigger, demo rigenerata, audit WCAG 0 violazioni (anche
   registro e pagina di accesso col banner), smoke Playwright.

## Limiti dichiarati

- Gli eventi di accesso con e-mail sconosciuta non appartengono a nessuna organizzazione: sono nel
  registro e nel log applicativo, non nella vista del Supervisor.
- Conservazione del registro: nessuna cancellazione dall'applicazione; la rotazione a fine periodo
  di conservazione è un'operazione del DBA (disattivando il trigger), da descrivere nell'offerta.
- Il blocco è per account; il rate limiting per IP va fatto sul reverse proxy / WAF.

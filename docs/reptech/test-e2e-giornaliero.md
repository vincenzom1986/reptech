# RepTech — test end-to-end giornaliero (RNF-TEST-OBB-008)

Ogni giorno un processo automatico apre la dashboard con un browser reale (Chromium, Playwright), accede
con un'utenza tecnica e verifica che il servizio funzioni come lo vede un utente.

- Script: `scripts/e2e_daily.py`
- Pianificazione: `.github/workflows/e2e-daily.yml` (GitHub Actions, ogni giorno alle 05:00 UTC, cioè
  07:00 in ora legale e 06:00 in ora solare a Roma; si può anche avviare a mano)

## 1. Cosa verifica

| Punto del requisito | Controllo | Criterio di successo |
|---|---|---|
| 1. Servizio online | API | `GET <E2E_URL>/api/health` risponde 200 `{"status": "ok"}` |
| 1. Servizio online | Interfaccia web | la pagina `<E2E_URL>` si carica e mostra il modulo di accesso |
| 2. Autenticazione | Credenziali non valide respinte | senza sessione `GET /api/auth/me` → 401; il login di un account **inesistente e casuale** → 401 con messaggio d'errore, nessun accesso all'applicazione |
| 2. Autenticazione | Accesso dell'utente tecnico | login dal modulo dell'interfaccia (banner con accettazione delle condizioni gestito se presente) → 200 e utente in sessione |
| 2. Autorizzazione | Profilo RepTech User | il ruolo è `member`; un'API riservata al Supervisor (`GET /api/audit/alerts`, sola lettura) → **403**; nel menu non compaiono *Monitoraggio modelli*, *Interscambio flussi*, *Configurazione* |
| 2. Autenticazione | Uscita | «Esci» riporta alla pagina di accesso e la sessione non è più valida (`/api/auth/me` → 401) |
| 3. Dashboard | Apertura del progetto | il progetto RepTech indicato (`E2E_PROJECT`) si apre e compare il menu RepTech |
| 3. Dashboard | Sezioni Home, Social e interazioni, News | ciascuna mostra indicatori numerici valorizzati e almeno un grafico, senza messaggi «Errore» né risposte 5xx dell'API |
| 3. Dashboard | Tabelle con dati | almeno una tabella con righe nelle tre sezioni (oggi: Social e interazioni) |

Ogni controllo è cronometrato e ha esito *superato*, *fallito* (con il motivo) o *saltato* (quando fallisce un
prerequisito: se l'accesso non riesce la dashboard non viene verificata). Il test è in **sola lettura**: non
modifica dati né configurazioni.

Effetti collaterali, voluti e innocui, nel registro di sicurezza: un accesso fallito con un'e-mail inesistente
(senza organizzazione, non conta negli allarmi dell'organizzazione), un `access.denied` dell'utente tecnico
(soglia di allarme: 10 in 24 ore), un accesso e un'uscita riusciti. L'account inesistente è casuale proprio
per non accumulare tentativi errati su account reali (blocco dopo `LOGIN_MAX_ATTEMPTS`, default 5).

## 2. Utenza tecnica

Serve un utente con ruolo **RepTech User** (`member`) nell'organizzazione che contiene il progetto RepTech,
dedicato al test (non usare un'utenza personale).

1. Un Supervisor (admin/owner) va in *Impostazioni → Membri* e invita, ad esempio,
   `e2e-monitor@<dominio>` con ruolo **membro**.
2. Si apre il link d'invito (arriva per e-mail; in ambiente non di produzione è anche nella risposta dell'API
   come `dev_link`), si indica il nome «Utente tecnico test E2E» e una password lunga e casuale.
3. La password va solo nei secret (§3) e in un gestore di password; non in chiaro nel repository.

Da riga di comando, con la sessione di un Supervisor (cookie in `cj.txt`):

```bash
curl -b cj.txt -H 'content-type: application/json' \
     -d '{"email":"e2e-monitor@<dominio>","role":"member"}' <URL>/api/orgs/invitations
curl -H 'content-type: application/json' \
     -d '{"token":"<token del link>","name":"Utente tecnico test E2E","password":"<password>"}' \
     <URL>/api/auth/accept-invite
```

Se l'utente venisse promosso a Supervisor il test **fallisce** di proposito (controllo di autorizzazione).

## 3. Configurazione dei secret

In GitHub: *Settings → Secrets and variables → Actions → New repository secret*.

| Secret | Obbligatorio | Esempio |
|---|---|---|
| `E2E_URL` | sì | `https://reptech.esempio.it` (indirizzo del frontend; l'API è su `/api` tramite il proxy nginx) |
| `E2E_EMAIL` | sì | `e2e-monitor@esempio.it` |
| `E2E_PASSWORD` | sì | password dell'utente tecnico |
| `E2E_PROJECT` | consigliato | `RepTech demo` (nome esatto del progetto) |

Senza `E2E_URL` il workflow termina **senza errore** con l'avviso «Test E2E non configurato»; con `E2E_URL`
ma senza e-mail o password fallisce. L'indirizzo deve essere raggiungibile dai runner GitHub (internet).
Facoltative nello script: `E2E_SUPERVISOR_SECTION` (voci di menu riservate al Supervisor, separate da virgola) e
`E2E_TIMEOUT_MS` (attesa massima per passo, default 30000).

NB GitHub: le esecuzioni pianificate partono solo dal ramo predefinito (il workflow deve essere su `main`) e
vengono sospese dopo 60 giorni senza attività nel repository: in quel caso riattivarle da *Actions*.

## 4. Esecuzione in locale

```bash
python -m venv .venv && .venv/bin/pip install playwright==1.63.0
.venv/bin/python -m playwright install chromium
E2E_URL=http://localhost:5200 E2E_EMAIL=e2e-monitor@… E2E_PASSWORD=… E2E_PROJECT="RepTech demo" \
  .venv/bin/python scripts/e2e_daily.py --json e2e-output/report.json --md e2e-output/report.md --out-dir e2e-output
```

Uscita `0` se tutti i controlli sono superati, `1` altrimenti (`2` se mancano le variabili). A video una riga
per controllo; `report.json` (dettaglio macchina) e `report.md` (tabella leggibile) riportano data e ora
(Europe/Rome), ambiente, utente, esito, durata e motivo di ogni controllo. In caso di errore si salva la
schermata `fallito-<controllo>.png` nella cartella `--out-dir`.

## 5. Storico dei risultati

- *Actions → Test E2E giornaliero*: una riga per giorno con l'esito (verde/rosso).
- Aprendo un'esecuzione, la pagina di riepilogo mostra la tabella del resoconto Markdown.
- In fondo alla stessa pagina l'artefatto `e2e-giornaliero-<n>` contiene `report.json`, `report.md` e le
  eventuali schermate; è conservato **90 giorni** (se il limite impostato per il repository è più basso,
  vale quello). Per una conservazione più lunga (es. evidenze di collaudo) scaricare periodicamente gli artefatti.

## 6. In caso di fallimento

1. Il job fallisce e GitHub invia una notifica e-mail a chi ha attivato il workflow pianificato (di norma il
   titolare del repository, secondo le sue impostazioni di notifica *Actions*).
2. Aprire l'esecuzione, leggere la tabella: il primo controllo *fallito* indica il punto del requisito
   coinvolto; i successivi *saltati* ne dipendono. Scaricare l'artefatto per la schermata.
3. Casi tipici:
   - **API/interfaccia non raggiungibili** → verificare servizio, DNS, certificato, `docker compose ps`,
     `GET /ready` del backend.
   - **Accesso dell'utente tecnico fallito** → password scaduta o cambiata, account bloccato
     (sblocco con il reset della password) o utente rimosso: ricreare/aggiornare e rilanciare.
   - **Autorizzazione** → l'utente tecnico ha ruolo diverso da `member`, oppure un'API/sezione del Supervisor è
     diventata accessibile a un RepTech User: **difetto di sicurezza**, da trattare come incidente.
   - **Dashboard** → indicatori vuoti, grafici assenti o messaggi d'errore: controllare i log del backend
     (`request_id` nelle risposte), l'esito dell'ultimo arricchimento e la presenza di dati nel progetto.
4. Dopo la correzione rilanciare a mano (*Run workflow*) e allegare l'esecuzione verde alla chiusura.

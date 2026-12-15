# Parte 4 della riorganizzazione: requisiti non funzionali di servizio

Data: 2026-12-12. Branch: `feat/requisiti-non-funzionali` (sopra `feat/unificazione-duplicati`).

## Obiettivo

Coprire i requisiti non funzionali del capitolato che toccano l'applicazione e non erano implementati. Le specifiche di dettaglio arrivano dalla Banca nella fase di impianto, quindi ogni parte è parametrica.

## Scelte

| Parte | Requisito | Scelta |
|---|---|---|
| Avvisi di manutenzione | RNF-LIV-OBB-002 | Pubblicazione dal Supervisor; fascia in cima a ogni pagina per tutti; e-mail ai referenti alla pubblicazione. Sotto le 24 ore: avviso, non blocco |
| Pagina di cortesia | RNF-LIV-OBB-004 | Schermata nell'interfaccia quando il backend non risponde, più pagina statica per il front door |
| Help Desk | RNF-LIV-OBB-006 | Form nell'applicazione con riferimento univoco e inoltro via e-mail; contatti configurabili. Nessun ticketing interno |
| Manuali | RNF-DOC-OBB-001 | Due manuali (User, Supervisor) in Markdown nel repository, PDF generato al momento con i contatti configurati |
| Password | RNF-SEC-OBB-003 | Regole sulle sole utenze locali; storico; cambio obbligato applicato nel controllo di sessione; preavviso in pagina e via e-mail |
| Anagrafica e ruoli | RNF-INT-OBB-004/005, RNF-ID-OBB-004 | File completi, tracciato configurabile, anteprima, esito registrato; utenti disattivati e non cancellati; ruolo `none` = nessun accesso; ruoli degli utenti della Banca non modificabili a mano. Trasferimento MFT escluso: cartella di deposito + comando |
| Accesso federato | RNF-ID-OBB-001/002 | SAML 2.0 SP-initiated, e-mail come identificativo, nessuna creazione al volo. Verifica della firma interna e ristretta, da rivedere o sostituire prima del collaudo |

## Menu

- Dashboard › **Assistenza** (tutti): Help Desk, manuali, cambio password.
- Amministrazione › **Anagrafica e ruoli da file**, **Avvisi di manutenzione**, **Help Desk** (Supervisor). Funzionano anche senza spazio di lavoro.

## Fuori perimetro

Client MFT, sistema di ticketing, front door per la pagina di cortesia statica, asserzioni cifrate e Single Logout, prova con l'Identity Provider della Banca.

Guida operativa: `docs/reptech/servizio.md`.

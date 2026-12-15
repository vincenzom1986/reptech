# Riorganizzazione, parte 1: menu e navigazione

Data: 2026-12-12. Branch: `feat/menu-navigazione` (sopra `feat/rdi-prova`).

## Perché

L'app web deve avere tre sezioni ad accesso separato per ruolo, con i nomi del capitolato: Dashboard (tutti),
Monitoraggio dei modelli e Interscambio Flussi (solo Supervisor). Oggi convivono il vecchio prodotto «listening»
e RepTech, i modelli stanno in tre posti, «Configurazione» mescola cose diverse e chi entra arriva su «Dati».

La riorganizzazione è in quattro parti; questa è la prima e dà la forma alle altre:
1. **Menu e navigazione** (questo documento).
2. Pulizia del vecchio prodotto listening.
3. Unificazione dei duplicati (valutazione, modelli, lettore dei contenuti).
4. Requisiti non funzionali mancanti (SAML, utenti da MFT, avvisi di manutenzione, manuali, Help Desk).

## Scelte dell'utente (2026-12-12)

- Struttura «compromesso»: le tre sezioni del capitolato più Amministrazione; dentro Dashboard le analisi sono raggruppate.
- Listening: nascosto, non eliminato.
- Rilascio prima del 17/12.
- Classificazione testi sotto Monitoraggio dei modelli, voce separata da Valutazione (la fusione è nella parte 3).
- Costruzione: barra laterale con gruppi apribili, sul modello del gruppo «Impostazioni» (strada A).

## Struttura

| Gruppo | Chi lo vede | Voci → pagina di oggi |
|---|---|---|
| **Dashboard** | tutti | Home · *Analisi*: Social e interazioni, News, Confronto social/news (ex Comparativa), Vista annuale · Enti vigilati · Report |
| **Monitoraggio dei modelli** | Supervisor | Playground · Valutazione su dataset · Classificazione testi · Bias · Modelli e retraining (le schede di Monitoraggio diventano voci) |
| **Interscambio Flussi** | Supervisor | Upload dizionari · Download indicatori |
| **Amministrazione** | Supervisor | Acquisizione dati (ex «Dati») · Utenti e ruoli (ex Organizzazione) · Modelli AI · Help online · Controlli sui campi · Registro di sicurezza · Conservazione dei dati (le schede di Configurazione diventano voci) |

- Supervisor = ruolo `admin` o `owner`; User = `member`.
- Pagina d'arrivo: Home per tutti.
- Barra in alto: nome dell'utente con il ruolo («RepTech User» / «RepTech Supervisor») e «Aiuto».
- Lo User vede solo Dashboard; «Dati» e «Organizzazione» per lui spariscono. Se una sezione non è ammessa per il
  ruolo, l'app mostra la Home (il backend applica già i permessi).
- Titolo della pagina: per Dashboard il nome esteso di oggi; per gli altri gruppi «Gruppo › Voce».
- L'aiuto in linea continua a usare le chiavi di oggi (`rt-monitor`, `rt-inter`, `rt-config`, `dati`…): le nuove
  voci puntano alla chiave del loro gruppo.

## Listening nascosto

- Impostazione `FEATURE_LISTENING` del backend, spenta di default, esposta da `GET /branding` (`listening`).
- Spenta: niente selettore dei progetti; si apre da solo lo spazio di lavoro RepTech (il primo progetto di tipo
  `reptech` dell'organizzazione). Se ce n'è più d'uno compare un selettore «Spazio di lavoro» con i soli progetti
  RepTech. Se non ce n'è nessuno: messaggio, e per il Supervisor il pulsante «Crea lo spazio di lavoro».
- Accesa: tutto come oggi per i progetti listening (selettore, menu Dati/Dashboard/Temi/Chiedi ai dati/Report,
  gruppo Impostazioni); i progetti RepTech usano comunque il menu nuovo.
- Le card età sono già solo nei progetti listening: spariscono con il selettore.

## Come

- `frontend/src/components/layout/nav.ts` (puro): sezioni, gruppi, voci, visibilità per ruolo, titoli, chiave
  dell'aiuto, scelta dello spazio di lavoro. Testato con vitest.
- `Sidebar.tsx`: gruppi apribili (`aria-expanded`, `aria-controls`, `aria-current`); il gruppo della voce attiva è
  aperto; Dashboard aperto all'ingresso.
- `ReptechMonitor`, `ReptechInterchange`, `ReptechConfig`: la scheda arriva dal menu (prop), via le barre di schede.
- `App.tsx`: pagina d'arrivo, controllo del ruolo, titoli, ruolo in barra, stato senza spazio di lavoro.
- Classificazione testi: il codice non si tocca, cambia solo la voce di menu.

## Fuori ambito

Parti 2, 3 e 4; indirizzi nell'URL per i link diretti; rinominare gli identificativi interni dei ruoli.

## Verifica

Test di `nav.ts` e del menu per ruolo; suite frontend, type check, build; test backend di `/branding`; percorso
nel browser da Supervisor e da User, compreso il giro completo di Classificazione testi.

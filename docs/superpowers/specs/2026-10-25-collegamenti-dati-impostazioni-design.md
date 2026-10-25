# Collegamenti, Dati, Impostazioni: un solo scopo per pagina — progetto

Data: 2026-10-25 · Richiesta dell'utente: «nella pagina dei collegamenti dovrei trovare anche, nella sezione Brandwatch, il tasto per collegarlo alle API come ora presente nella sezione Dati. Le due sezioni vanno riviste, ottimizzate e rese coerenti al loro scopo, così risulta confusionario; e poi farlo per tutte le altre sezioni.»

Decisione già presa dall'utente: **tutto ciò che riguarda l'API di Brandwatch vive in Collegamenti** (accesso, scelta progetto e query, date, «scarica ora», frequenza della sincronizzazione).

## 1. Problema

La stessa funzione si trova in più pagine e una pagina mescola scopi diversi.

| Funzione | Dove si trova oggi |
|---|---|
| Accesso a Brandwatch (login/token, per utente) | Impostazioni → `BrandwatchTokenSection` |
| Scelta progetto/query, date, «scarica ora», frequenza | Dati → Importa dati → scheda «Da Brandwatch» (`BrandwatchUploadTab`) |
| Sincronizzazione automatica (frequenza, on/off, rimuovi) | Dati → `BwSyncCard` |
| Stato di Brandwatch | Collegamenti (sola lettura) |
| Feed RSS e GDELT («Fonti automatiche») | Dati → `SourcesPanel` |
| Chiavi dei modelli AI | Impostazioni → «Chiavi LLM» (`ProviderKeyRow`) |
| Stato delle chiavi AI e modello predefinito | Collegamenti (sola lettura) |

## 2. Principio: un posto solo per funzione, uno scopo per pagina

| Pagina | Scopo (una frase, anche nel sottotitolo) | Contiene |
|---|---|---|
| **Collegamenti** | Dove colleghi e configuri da dove arrivano i dati e l'AI | Brandwatch API (accesso, scarico, sincronizzazione), fonti automatiche RSS/GDELT, chiavi e modello AI; stato di tutto il resto |
| **Dati** | Cosa c'è nel progetto | Import da file, elenco dei dataset, tabella delle mention, arricchimenti (sentiment, età) |
| **Impostazioni** | Persone e organizzazione | Membri, preferenze |
| **Report** | Cosa esce dal tool | Insight e esportazioni (invariato) |

Nessuna funzione viene tolta o riscritta: si **sposta** il componente esistente nella pagina giusta.

## 3. Mappa degli spostamenti (progetti di tipo ascolto)

| Componente | Da | A |
|---|---|---|
| `settings/BrandwatchTokenSection` | Impostazioni | Collegamenti → Brandwatch, passo 1 «Accesso» |
| `BrandwatchUploadTab` | Dati (scheda «Da Brandwatch» di `UploadPanel`) | Collegamenti → Brandwatch, passo 2 «Scarica dati» |
| `BwSyncCard` | Dati | Collegamenti → Brandwatch, passo 3 «Sincronizzazione automatica» |
| `sources/SourcesPanel` | Dati | Collegamenti → «Feed RSS e GDELT» |
| `settings/ProviderKeyRow` (lista «Chiavi LLM») | Impostazioni | Collegamenti → «Chiavi dei modelli AI» |
| `UploadPanel` | Dati | resta in Dati, **solo scheda «Da file»** |
| `DatasetList`, `MentionsTable`, `EnrichDataPanel` | Dati | restano in Dati |
| `MembersSection` | Impostazioni | resta in Impostazioni |

Rimandi lasciati dietro ogni spostamento:
- **Dati:** un riquadro in cima «Vuoi collegare una fonte (Brandwatch, feed, API)? Vai a Collegamenti», con pulsante. Un progetto vuoto deve poter partire da qui sia con un file sia con un collegamento.
- **Impostazioni:** al posto delle chiavi AI e del token Brandwatch una riga con pulsante «Gestisci in Collegamenti».

## 4. Come funziona Collegamenti

- Le quattro famiglie e le schede di oggi restano (stati veri, «Da collegare», «In arrivo»…).
- Le schede con controlli spostati (**Brandwatch API**, **Feed RSS e GDELT**, **Chiavi dei modelli AI**) hanno il pulsante **Gestisci**. Apre il pannello sotto la scheda, nella stessa pagina, con i controlli veri. Un pannello alla volta; richiudibile; accessibile da tastiera (`aria-expanded`).
- Il pannello Brandwatch ha tre passi in ordine: 1 Accesso → 2 Scarica dati → 3 Sincronizzazione automatica. I passi non ancora possibili sono spiegati (es. «Prima salva l'accesso»), non nascosti.
- Le schede senza controlli (Sprinklr, Apify, Excel/CSV/PPTX) mantengono il rimando alla pagina giusta («Apri Dati», «Apri Report»).
- Navigazione: chi arriva da Dati o da Impostazioni atterra su Collegamenti con la scheda giusta **già aperta** (stato `focus` in `App.tsx`, passato a `ConnectionsPage`).
- Se due controlli fanno la stessa cosa (oggi `BrandwatchUploadTab` contiene anche la frequenza della sincronizzazione, come `BwSyncCard`), non si toglie nulla: il piano verifica nel codice se uno è davvero ridondante, e lo si elimina solo con un test che lo dimostra.

## 5. Permessi (invariati)

- Accesso e scarico Brandwatch: **per utente**, come oggi (il token è di chi lo salva; la sincronizzazione usa l'utente che l'ha creata, campo `bw_sync.user_id`).
- Fonti automatiche e chiavi AI: solo admin/owner. Gli altri vedono la scheda con lo stato e senza il pulsante Gestisci.
- Se una lettura dello stato fallisce, la scheda dice «Stato non disponibile» (come oggi).

## 6. Cosa non cambia

- **Progetti RepTech:** menu diverso, nessuna pagina Collegamenti. Per loro Dati continua a mostrare `SourcesPanel` e `UploadPanel` com'è, e Impostazioni tiene token e chiavi (`UploadPanel` riceve la prop `allowBrandwatch`, `false` solo per i progetti di ascolto; Impostazioni riceve il tipo del progetto).
- Backend e database: nessuna modifica, nessuna migrazione.
- Comportamento di ogni funzione spostata.

## 7. Verifica

1. Test unitari sulla logica (`lib/connections.ts`: nuovo campo `manage` per le schede con Gestisci; regola dei permessi).
2. Per ogni funzione spostata, prova dal vivo prima e dopo: salvare/rimuovere l'accesso (senza lasciare password in file), elenco progetti e query Brandwatch, stato della sincronizzazione, aggiunta/rimozione di una fonte RSS di prova, test di una chiave AI. **Nessuna chiamata a pagamento** (scarico di grandi periodi, generazione AI) senza il tuo ok.
3. Controllo di cliccabilità e di layout (script esistenti) su Collegamenti, Dati e Impostazioni a 1440, 1024 e 800 px.
4. `uxaudit` prima e dopo, per misurare se le pagine sono più chiare.
5. Suite vitest e build.

## 8. Rischi

- **Spostare un componente che usa lo stato della pagina di origine** (es. `onCollected` di `SourcesPanel` ricarica Dati). Collegamenti deve poter segnalare «nuovi dati» a Dati: si mantiene la stessa funzione di ricarica passandola da `App.tsx`.
- **Utenti abituati** alla scheda «Da Brandwatch» in Dati: il riquadro di rimando e l'apertura diretta della scheda giusta limitano lo smarrimento.
- **RepTech condivide Impostazioni e Dati:** per questo il comportamento dipende dal tipo di progetto e c'è un test per entrambi.

## 9. Fasi

- **Fase 1 (questo progetto):** Collegamenti, Dati, Impostazioni.
- **Fase 2 (progetto a parte, stesso metodo):** esame dello scopo di ogni altra pagina (Sintesi, Positivo, Neutro, Negativo, Conversazioni rilevanti, Community, Trend, Web analytics, Report completo, Temi), una per volta, con critica di design e accessibilità (plugin Design) e audit dei percorsi (plugin UX Agent Skills) se installati.

## 10. Fuori perimetro

- Nuovi connettori (GA4, Adobe, import CSV delle sessioni, e-mail/Slack): restano «In arrivo».
- Nuovo aspetto grafico dei componenti spostati.
- Salvare nel database la scelta dei progetti nascosti.

## 11. Aggiunte approvate dopo la prima stesura (stesso giorno)

**A. Pagina Temi dentro il Social web listening.** Il gruppo diventa: 01 Sintesi, 02 Positivo, 03 Neutro, 04 Negativo, 05 Conversazioni rilevanti, 06 Community, 07 Trend, **08 Temi**. **«Report completo» ha un gruppo «Report» tutto suo** (dopo Web analytics; scelta dell'utente: ospiterà gli output di tutte le aree quando saranno disponibili). «Strumenti» resta con **Dati** e **Collegamenti**. Il pulsante «Aggiorna temi» (chiamata AI a pagamento, con conferma) resta dentro la pagina. Solo progetti di ascolto: RepTech invariato. *Scelta dell'utente («forse accorpata nella sezione listening»); non risposta alla domanda a opzioni, quindi si è applicata l'opzione consigliata.*

**B. Grafico dell'andamento giornaliero in tutte le sezioni sentiment**, non solo in Sintesi e Negativo:
- presente in Sintesi (tre linee), Positivo, Neutro e Negativo (una linea ciascuna), stesso componente `LineChart`;
- **scala propria di ogni pagina** con tacche tonde (0, 50, 100…), non più il massimo condiviso di tutte le pagine (che schiacciava le linee sul fondo); una nota sotto il titolo dice «scala di questa sezione»; si toglie la proprietà `scaleRows` introdotta oggi;
- più leggero: linea più sottile (2,4 → 1,8), riempimento più tenue (0,07 → 0,05), grafico più basso (220 → 200 unità). Il dettaglio dei numeri si cambia in un solo punto (costanti in `LineChart.tsx`).
*Applicata l'opzione consigliata («una scala per sezione, tacche tonde»); se non va bene si passa a una scala unica cambiando una riga.*

**C. Skill e plugin.** Il progetto usa le skill già presenti (progettazione, piano, test, verifica finale, `uxaudit`). I plugin «Design» e «UX Agent Skills» sono proposti ma non installati: per la Fase 2.

Stato: Fase 1 realizzata (2026-10-25).

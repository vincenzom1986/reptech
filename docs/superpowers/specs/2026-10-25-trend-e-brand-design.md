# Trend e brand: brand più citati, scelti dall'utente con proposta dell'AI — progetto

Data: 2026-10-25 · Richiesta dell'utente: «nella sezione trend ci fossero anche i nomi dei brand più citati, cliccabili anche quelli per vedere i post. Magari la sezione andrà chiamata in un altro modo.» Scelte dell'utente: lista dei brand **decisa dall'utente con aiuto dell'AI** (opzioni «li scegli tu, con aiuto» + «con l'AI, una volta sola» integrate); nome della sezione **«Trend e brand»**.

## 1. Cosa si costruisce

1. **Funzione «Suggerisci brand»** sul server: legge un campione dei post, chiede a un modello AI i brand più citati, **verifica ogni proposta sui dati reali** e restituisce fino a 10 proposte pulite. Non salva nulla.
2. **Scheda «Brand tracciati» in Collegamenti** (gruppo Social web listening) con **Gestisci**: elenco dei brand (nome + parole chiave) modificabile, pulsante «Suggerisci con AI» con conferma di costo, proposte da spuntare, Salva.
3. **Sezione «Trend e brand»** (ex Trend): in cima la scheda **«Brand più citati»** con barre cliccabili che aprono il pannello dei post; sotto resta il contenuto di oggi (andamento per mese, temi per mese, «Prodotti per mese» che ora avrà dati). Senza brand configurati la scheda lo dice e porta a Collegamenti con il pannello già aperto.

I brand salvati sono i «brand tracciati» che il tool già conosce (config `tracked_brands`, massimo 10, 1-20 parole chiave ciascuno, store `mention_brand`, filtro «Prodotto», confronto brand): nessun nuovo concetto di dato.

## 2. Server

- **`POST /projects/{id}/brands/suggest`** (body opzionale `{model?: string}`), nuovo file `app/api/brands.py`.
  - Permesso: **admin/owner** (costa denaro), stessa dipendenza usata da `app/api/sources.py`. Progetto di altra organizzazione → 404. Nessuna chiave AI → **409** con il messaggio esistente (`NoProviderConfiguredError` si lascia propagare). Errore del modello → 502 con testo chiaro.
  - Campione per l'AI: `sample_for_taxonomy(rows, cap=300)` (testi senza duplicati, mix di sentiment, alta reach prima, testi troncati) su righe senza spam/duplicati.
  - Prompt (italiano): restituisci SOLO un array JSON di oggetti `{"name": …, "keywords": […]}` con fino a 12 brand/marchi/aziende/prodotti citati nei testi, 1-5 parole chiave ciascuno (varianti di scrittura), niente luoghi, persone o parole comuni.
  - **Parsing difensivo** (`ai/brand_suggest.py`): estrae l'array JSON dal testo del modello; qualsiasi errore → lista vuota, mai un'eccezione.
  - **Pulizia** (`clean_suggestions`, funzione pura): nome ≤ 40 caratteri, parole chiave ≥ 3 caratteri, senza doppioni (senza distinzione di maiuscole), 1-5 per brand; scarta i brand già tracciati (stesso nome) e i doppioni; massimo 10.
  - **Verifica sui dati** (`brand_store.match_counts(texts, brands) -> dict[str, int]`, pura, stesso motore `assign_themes` che usa lo store, quindi stessa regola di corrispondenza): conta le mention in cui compare ciascun brand su un **campione di verifica di 5.000 testi**; i brand con **0** vengono scartati. La risposta dice «trovato in N testi su M controllati».
  - Risposta: `{"suggestions": [{"name", "keywords", "sample_mentions"}], "checked": M}`. Memorizzata nella cache dei pannelli con chiave `(progetto, versione dei dati, firma dei brand già tracciati, modello)`: riprovare con gli stessi dati non costa di nuovo.
- Nessuna migrazione. Il salvataggio usa l'`index-config` esistente (PUT), che avvia da solo la ricostruzione dello store dei brand.

## 3. Interfaccia

- **Modello delle schede** (`lib/connections.ts`): nuova scheda `brands` «Brand tracciati» nel gruppo listening; `ConnectionManage` guadagna `"brands"`; stato «Collegato» con l'elenco dei nomi se ce n'è almeno uno, altrimenti «Da collegare» («Nessun brand: aggiungili o fatti proporre dall'AI»); `manage` solo per admin/owner, per gli altri stato «Gestito da admin» (stessa regola di feed e chiavi AI).
- **`BrandsManager`** (Collegamenti → Brand tracciati → Gestisci): legge la configurazione, modifica **solo** `tracked_brands` e salva l'intera configurazione riletta (il PUT sostituisce tutto; l'editor non deve cancellare altre impostazioni). Logica in funzioni pure `lib/brands.ts`: `parseKeywords`, `mergeBrands` (unisce le proposte scelte senza doppioni e rispettando il limite di 10), `cleanBrands` (scarta righe vuote), `validateBrands` (messaggio in italiano). «Suggerisci con AI»: prima una conferma («Verrà fatta una chiamata a un modello AI a pagamento su circa 300 post. Continuare?»); poi le proposte come caselle con nome, parole chiave e «trovato in N testi su M»; «Aggiungi selezionati» le porta nell'elenco (non salva); «Salva» salva. Dopo il salvataggio: «Salvato. I conteggi si aggiornano in pochi minuti.» Gli errori (409 senza chiave, 502) si leggono in chiaro.
- **«Trend e brand»**: cambia il nome in menu (`lib/nav.ts`), titolo e sottotitolo (`App.tsx`), elenco del Report, script di controllo (`scripts/layout_audit.py`, `scripts/click_audit.py`). La scheda «Brand più citati» usa il componente `Bars` per `pr` (già cliccabile verso il pannello dei post). Senza brand: testo «Nessun brand configurato» e pulsante «Configura i brand» che porta a Collegamenti con la scheda aperta (`go("brands")` nel contesto delle sezioni, gestito in `App.tsx`).

## 4. Cosa non cambia

Backend degli altri endpoint, RepTech, permessi esistenti (il PUT di `index-config` resta com'è: oggi accetta qualsiasi membro del progetto — nota onesta, fuori perimetro), calcolo dei brand negli altri grafici, filtro «Prodotto».

## 5. Verifica

1. Test del server con AI simulata (DI come `peak_summary`): garbage/non-JSON → lista vuota; doppioni e brand già tracciati scartati; massimo 10; zero corrispondenze scartate; conteggi coerenti con `assign_themes`; 409 senza chiave; 404 fra organizzazioni; 403 per un membro non admin; progetto senza testi → 200 e lista vuota; seconda chiamata identica usa la cache (il generatore non viene richiamato).
2. Test frontend delle funzioni pure e del modello delle schede (permessi, stato).
3. Prove dal vivo **senza chiamare l'AI** (a meno che l'utente non dia il via): scheda in Collegamenti, editor, salvataggio di un brand di prova con parole chiave nei dati e verifica del conteggio, poi ripristino della configurazione originale; clic su una barra → pannello dei post con lo stesso numero della barra.
4. Controlli di cliccabilità e layout, vitest, build; `uxaudit` dopo (richiesta dell'utente).

## 6. Rischi

- **Costo AI:** conferma esplicita, cache, campione di soli 300 testi.
- **Brand inventati:** scartati se non compaiono nei dati; l'utente modifica nome e parole chiave prima di salvare.
- **Parole chiave ambigue** (es. «Eni» in altre parole): la regola di corrispondenza usa parole intere; l'utente può correggere.
- **Tempo di ricostruzione dello store** dei brand su progetti grandi (qualche minuto): lo dice il messaggio dopo il salvataggio.
- **Configurazione sostituita per intero** dal PUT: l'editor rilegge prima di scrivere.

## 7. Fuori perimetro

Riconoscimento automatico senza AI, brand come filtro in altre sezioni (già esiste «Prodotto»), grafico per brand nel tempo oltre a «Prodotti per mese», ruolo minimo sul PUT di `index-config`.

Stato: realizzato (2026-10-25).

# Audit UX — Research.Insight

**Data:** 2026-10-23 · **Ambiente:** http://localhost:5200, finestra 1024 px · **Progetto:** Test01 (77.131 mention) · **Modalità:** sola lettura

Già noti e non ri-diagnosticati qui: [06-audit-funzionale.md](06-audit-funzionale.md) (lentezze, riavvio backend, classifiche sporche) e [07-audit-cosa-togliere.md](07-audit-cosa-togliere.md) (filtro brand non applicato su Temi/Chiedi, indice di Visibilità pesato sulla reach).

## Come è stato fatto (e cosa non garantisce)

- **Parte automatica (skill uxaudit, catalogo L1/L2):** 34 controlli → 16 superati, 4 bocciati, 14 rimandati al giudizio visivo. Lo script **non sa fare il login**, quindi ha visto **solo la schermata di accesso**. Workspace: `.agents/uxaudit/research-insight/iteration-1/` (ignorato da git).
- **Percorsi da utente autenticato:** percorsi a mano nel browser integrato con i criteri della skill (Capire · Decidere · Agire · Recuperare).
- **Limite dichiarato:** la pipeline completa di uxaudit usa agenti giudici separati che vedono solo gli screenshot, senza conoscere il progetto. Qui un solo agente ha fatto tutti i ruoli, quindi **manca l'isolamento** tra chi conosce l'app e chi la giudica. RepTech non è testabile (nessun progetto reptech). Import con file vero, insight AI, "Chiedi" e "Aggiorna temi" non sono stati eseguiti (sola lettura, nessun costo LLM).

## Esiti per percorso

| Percorso | Esito | Cosa blocca o confonde | Prova |
|---|---|---|---|
| **1. Accesso** | ✅ pass, con rischi UI | La pagina di login non ha un titolo `h1` (WCAG 1.3.1). Il catalogo segnala anche il "look da template": font di sistema generico, ombre standard delle card, componenti shadcn senza personalizzazione evidente. | Catalogo: `accessibility/heading-skip-levels`, `ai-slop/generic-font-stack`, `generic-card-shadow`, `shadcn-signature` = fail |
| **2. Creare un progetto** | ✅ pass | Dopo i fix di oggi: il nome si scrive subito, Invio crea il progetto e il selettore mostra il nome. | Prova end-to-end del 23/10 (progetti di prova 93-95 creati e cancellati) |
| **3. Capire lo stato della reputazione (Dashboard)** | ❌ fail — *Capire* | (a) La terza card in alto è **"REACH TOTALE 0"**: grande e in primo piano, ma il dato non esiste. (b) Gli **indici** (Visibilità 24,6, Reputazionale −25,2) stanno **sotto 3 card chiuse**. (c) Il Reputazionale **non dice la scala**; la Visibilità sì ("0–100"). (d) **10 pulsanti "Mostra/Genera"**: buona parte della Dashboard resta vuota finché non si clicca. (e) Numeri formattati in modo incoerente: "75322" e "58675" senza punto, "30.571" con il punto. (f) La Dashboard dice 75.322 menzioni, la sezione Dati 77.131, e nessuno spiega che la differenza sono spam e duplicati esclusi. | Screenshot della Dashboard su Test01; conteggio dei pulsanti lazy via DOM = 10 |
| **3b. Leggere i grafici scorrendo** | ⚠️ funziona male — *Capire* | La **barra dei filtri fissa è semitrasparente** (sfondo all'80% con leggera sfocatura): scorrendo, grafici e ciambella si vedono sotto le etichette dei filtri. Nelle card "Più positiva / Più negativa" il bottone **"Mostra post rappresentativo" esce dalla card di 81 px**, e il testo accanto finisce in una colonna strettissima. | `bg-background/80 backdrop-blur-sm` misurato via DOM; bottone `right` 840 contro card 759 (e 1057 contro 975) |
| **4. Esplorare i temi** | ❌ fail — *Capire / Decidere* | (a) In cima si legge l'ID tecnico del modello (`openrouter/deepseek/deepseek-chat`). (b) Il grafico a bolle "volume × sentiment × reach" non ha etichette sulle bolle: senza passarci sopra col mouse non si sa quale tema è quale. (c) **10 temi su 13** hanno il badge "⚠ ricorrenza/promo": un avviso ovunque non segnala più niente. (d) "Aggiorna temi" è il bottone principale (viola) accanto al selettore del modello: è un'azione a pagamento, ma non c'è nessun avviso sul costo. | Screenshot Temi; conteggio DOM: 13 card, 10 con badge |
| **5. Chiedere ai dati** | ✅ pass | Buono stato vuoto, con 3 domande d'esempio cliccabili. Due difetti minori: l'etichetta del modello è tagliata ("DeepSeek V3 · ottimo qualit…"), e la frase "Più in alto = qualità migliore" descrive l'ordine della tendina, non aiuta a scegliere. | Screenshot "Chiedi ai dati" |
| **6. Esportare un report** | ⚠️ funziona male — *Capire* | I filtri del Report **non mostrano il brand**, che invece c'è in Dashboard, e la frase "I file rispettano i filtri correnti (data/canale)" non nomina spam, duplicati e brand. L'utente non sa con certezza cosa finirà nel file. | Screenshot Report |
| **7. Importare dati** | ⚠️ parziale — *Recuperare* ok | Cliccando "Analizza" senza file appare un messaggio chiaro ("Seleziona uno o più file"). Però la zona di caricamento dice "CSV · Excel · zip" e **non cita il JSON**, che l'app accetta (export Apify). I dataset si chiamano `ConversationStreamDistribution_<uuid>` con "5692/10000 righe": non si capisce cosa sia quel 10000. L'import con file vero non è stato eseguito. | Messaggio d'errore letto via DOM; screenshot della sezione Dati |
| **8. Impostazioni** | ✅ pass, con note | Nel testo delle chiavi LLM compare il termine tecnico ".env". Le impostazioni degli indici stanno in fondo alla Dashboard e non qui: due posti diversi per configurare. Tra i membri c'è un invito residuo **`uxaudit-test@example.com`** (non creato da questo audit, non toccato). | Screenshot Impostazioni |

## Proposte di miglioramento, ordinate per impatto

1. **Rifare la cima della Dashboard.** È la prima cosa che vede un manager, e oggi trasmette l'informazione sbagliata.
   - Mettere in testa indici e KPI che hanno davvero un dato.
   - Togliere o spostare "Reach totale" quando la copertura è sotto il 15%.
   - Aggiungere la scala all'indice reputazionale.
   - Caricare da soli i pannelli economici (cosa sta cambiando, confronto brand, entità) e lasciare il bottone solo a quelli che costano: riepilogo AI e post su richiesta.
   - Formattare tutti i numeri con il punto delle migliaia.
   - Scrivere accanto al totale "esclusi N spam/duplicati".
2. **Una barra filtri affidabile ovunque.**
   - Sfondo opaco.
   - Gli stessi filtri, brand compreso, in ogni sezione dove si applicano; dove un filtro non si applica, dirlo esplicitamente. È lo stesso problema della proposta n. 1 del report 07.
   - Il testo degli export deve elencare tutti i filtri usati.
   - Correggere il bottone che esce dalla card nei riquadri sentiment.
3. **Temi leggibili e sicuri.**
   - Nomi sulle bolle (almeno sulle 5 più grandi).
   - Badge "ricorrenza/promo" solo quando è un'eccezione (soglia più alta), oppure trasformato in un indicatore graduato.
   - Al posto dell'ID tecnico, il nome leggibile del modello.
   - "Aggiorna temi" come azione secondaria, con conferma e una stima del costo.

---

## Stato al 2026-10-24

| Punto | Stato | Nota |
|---|---|---|
| Percorso 2, creare un progetto | ✅ | Confermato dopo i fix (colonna `kind`, focus, colore del bottone) |
| Dashboard: "Reach totale 0" in evidenza | ✅ | L'indice di Visibilità non dipende più dalla reach vuota (peso ridistribuito e dichiarato); quando la reach manca la card diventa una nota "non disponibile" e non un KPI a zero |
| Dashboard: riepilogo AI | ✅ | La card "Sintesi per il management" mostra l'insight salvato (stesso testo di Report e slide) |
| Filtro brand uguale ovunque | ✅ | Il brand vale su Temi, Chiedi ai dati ed export; una sola barra dei filtri (`FiltersBar`) opaca e fissa in alto su Dashboard, Temi, Chiedi ai dati e Report |
| Invito residuo `uxaudit-test@example.com` | ✅ | Rimosso |
| Cima della Dashboard, 10 pulsanti "Mostra", numeri incoerenti, scala del Reputazionale | ✅ | Indici subito sotto i filtri con la scala, un solo formato per i numeri (`lib/formatNumber`), pannelli economici in auto-caricamento, i restanti in una riga "Approfondimenti" |
| Temi: etichette sulle bolle, badge promo, nome del modello, costo di "Aggiorna temi" | ✅ (nome del modello ⏳) | Nome sulle 6 bolle più grandi, tooltip sul criterio del badge (dopo la rigenerazione: 1 tema su 8, prima 10 su 12), conferma inline con avviso di costo; l'id tecnico del modello resta visibile |
| Import: zona di caricamento che non cita JSON, nomi dei dataset | ⏳ aperto | — |

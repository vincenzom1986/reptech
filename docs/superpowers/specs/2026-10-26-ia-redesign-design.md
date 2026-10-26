# Riordino dell'architettura informativa e redesign — proposta (da approvare)

Data: 2026-10-26. Stato: **approvata il 2026-10-26** (sentiment unico sì; Web analytics resta «in arrivo» in menu; pillola AI in fondo alla barra laterale sì). Parte da: giudizio uxaudit giro 6 (prima impressione, momenti di piacere) e dalla richiesta «ottimizzare posizioni, testi, rappresentazioni, snellire ed eliminare output ripetitivi».

## 1. Per chi e con quale tesi
- **Chi:** analisti di reputazione e social listening (anche clienti esterni), che aprono il tool ogni giorno.
- **Tesi (una frase):** «Capisci cosa si dice del tuo brand, perché e dove intervenire partendo dai tuoi dati.»
- **Ordine delle domande a cui il tool risponde:** 1) Cosa succede? 2) Dove si concentra e perché? 3) Chi ne parla? 4) Cosa porto via (report)?

## 2. Cosa c'è oggi e dove si ripete (misurato sulle pagine vere)
| # | Ripetizione | Dove |
|---|---|---|
| R1 | **Positivo, Neutro e Negativo sono la stessa pagina tre volte**: riquadri numerici, grafico per giorno, «Temi nel…», «Prodotti nel…», «Canali nel…», tabella dei post. | 3 voci di menu |
| R2 | La Sintesi mostra già sentiment per tema e per canale; le tre pagine lo rifanno una per una. | Sintesi + 3 pagine |
| R3 | I numeri del sentiment compaiono 3 volte: riquadri «Positive» e «Negative», ciambella, sentiment netto. | Sintesi |
| R4 | Il riquadro Insight apre 8 pagine e ripete ciò che grafici e barre mostrano subito sotto («temi principali: A, B, C»). | 8 pagine |
| R5 | Il Report completo ristampa gli Insight di ogni sezione. | Report |
| R6 | Banner a tutta larghezza «68% senza tema» su quasi ogni pagina, più il contatore «18.624 mention con data su 18.624» quando i due numeri coincidono. | tutte |
| R7 | «Traffico del sito» e «Social e sito a confronto» sono due voci di menu che mostrano solo «in arrivo». | 2 voci di menu |
| R8 | Barra in alto con 5 elementi (titolo, sottotitolo che va a capo, Report completo, pillola AI con i costi, Aiuto, utente, Esci) su 2 righe non allineate. | tutte |

## 3. Nuova alberatura (da 11 a 8 voci: 4 + 2 Web analytics invariate + Report + Strumenti)
```
Capire
  1 Sintesi              frase di apertura · 4 numeri · «bilancia» del sentiment · andamento · dove si concentra
  2 Sentiment            UNA pagina con interruttore Negativo | Neutro | Positivo (apre su Negativo)
  3 Conversazioni        schede: Post rilevanti · Risposte · Media · Promoter e detractor (assorbe «Community»)
  4 Temi e brand         schede: Temi · Nel tempo e brand (assorbe «Trend e brand»)
Report
  5 Report completo      una frase per sezione + analisi AI (con avviso se vecchia) + esportazioni + Chiedi ai dati
Strumenti
  Dati · Collegamenti · Impostazioni
```
- **Web analytics** (decisione di Vincenzo): resta in menu con le sue due voci, come «in arrivo», finché non ci saranno dati per provarla. Nessun cambiamento.
- **Indirizzi vecchi:** `positivo`, `neutro`, `negativo`, `community`, `trend` restano come scorciatoie che aprono la scheda giusta (nessun link rotto: i grafici e gli Insight che oggi saltano a quelle pagine continuano a funzionare).
- RepTech e le altre aree non si toccano.

## 4. Regole per snellire
1. **La bilancia** (cosa memorabile del redesign): tre segmenti proporzionali con i numeri veri (es. Negativo 3.826 · 21% — Neutro 14.155 · 76% — Positivo 643 · 3%). Sostituisce i riquadri «Positive/Negative», la ciambella e tre voci di menu: **è anche il comando** che porta alla pagina Sentiment.
2. **Quattro numeri chiave** in Sintesi (mention, sentiment netto, reach, interazioni) al posto di sei.
3. **Insight: al massimo 3 frasi**, e solo frasi che dicono il «perché» (anomalia, causa, cosa è cambiato). Spariscono quelle che ripetono ciò che grafico o numeri mostrano già.
4. **Report:** una sola frase per sezione (la prima dell'Insight), poi analisi AI, esportazioni, domande. Niente più elenco completo ripetuto.
5. **Avvisi:** il banner «68% senza tema» diventa una piccola etichetta accanto al contatore, con il link ai Temi; il contatore compare solo se differisce dal totale.
6. **Barra in alto:** titolo, sottotitolo (una riga), un solo pulsante («Report completo»). La pillola AI, «Aiuto», utente ed «Esci» passano in fondo alla barra laterale; la pillola mostra solo «AI accesa» (i costi al passaggio del mouse, e per intero in Collegamenti).
7. **Larghezze:** le barre a tutta pagina (etichetta a sinistra, numero a destra lontanissimi) passano a due colonne o a larghezza massima leggibile.

## 5. Voce e testi
Verbi semplici, frasi concrete, ogni stato vuoto dice cosa fare. Esempi: «Più di due post su tre non hanno ancora un tema: creane uno» al posto di «Il 68% delle mention non ha nessun tema…»; «Nessun brand: aggiungine uno per confrontarli» al posto di «Nessun brand configurato». Parola unica: «mention». «Reset» → «Azzera filtri».

## 6. Fasi di realizzazione (una alla volta, con revisione indipendente e prova dal vivo)
- A. Barra in alto, barra laterale in fondo, riga dei filtri, etichetta «senza tema».
- B. Sentiment unificato + bilancia + Sintesi a 4 numeri (le tre pagine diventano una).
- C. Conversazioni (con Community) e Temi e brand (con Trend). Web analytics invariato.
- D. Regola «max 3 frasi» per gli Insight e Report snellito.
- E. Passata sui testi, test, nuovo giudizio uxaudit (giro 7).

## 7. Rischi e cosa NON cambia
- Cambiare il menu cambia le abitudini: per questo restano le scorciatoie e le vecchie voci si trovano ancora come schede.
- Si perde una pagina «Neutro» dedicata: diventa una scheda. La tabella «Domande degli utenti» (oggi solo nel Neutro) si sposta in Conversazioni.
- Non si toglie nessun dato: si tolgono ripetizioni e si spostano blocchi.
- Dati, calcoli, filtri e funzioni AI restano identici.

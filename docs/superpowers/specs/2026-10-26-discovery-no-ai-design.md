# Scoperta di temi e brand senza AI — progetto

**Obiettivo.** Un'azione esplicita «Scopri temi» (pagina Temi) e «Suggerisci dai dati» (Collegamenti → Brand tracciati) che propone temi, sottotemi e brand usando solo statistica sui testi: nessuna AI, nessun costo, funziona con AI spenta.

**Regole.**
- Sono PROPOSTE: nulla viene salvato da solo. I temi entrano nell'editor manuale esistente (`ThemeEditor`, `PUT /themes/manual`), i brand nell'editor `BrandsManager`. L'utente modifica e salva.
- Deterministico (stesso input → stesso output), spiegabile (ogni proposta mostra le parole chiave e quante mention copre), etichettato «calcolato dai dati, senza AI».
- Veloce: lavora su un campione a passo regolare di al massimo 10.000 testi (`exact` se il progetto è più piccolo); copertura reale poi misurata con gli store esistenti (`brand_store.match_counts`, anteprima dei temi manuali). Nessuna libreria nuova (niente sklearn/networkx).
- Solo lettura, cache nel pannello LRU (`graph_cache.panels`), mai AI, mai righe `ai_usage`.
- Rispetta il filtro «spam/duplicati esclusi» come il resto dei pannelli.

**Metodo temi** (porting dello spike `spike_cluster.py`): parole ≥4 lettere senza URL/@/#, tolte stopword IT/EN (`insights.STOPWORDS`) e parole di servizio; tengono le parole presenti in ≥15 documenti (soglia scalata sul campione) e ≤20% dei documenti; si prendono le 260 con punteggio frequenza×log(N/frequenza); similarità di co-occorrenza `c/sqrt(df_a·df_b)` con soglie (c≥6, s≥0,10); comunità per propagazione di etichette (25 giri, ordine fisso, pareggi deterministici); gruppo valido se ≥3 termini. Copertura di un gruppo = mention del campione con ≥2 termini del gruppo. Sottotemi: un tema che copre >35% del campione viene ri-diviso ripetendo il metodo sul solo suo sottoinsieme (profondità 1). Rumore: scarta gruppi i cui termini sono tutti nella lista «conversazione generica» (ciao, scritto, link, meglio, caso…), e termini già brand tracciati. Nome proposto = parola più caratteristica; l'utente lo rinomina.
**Hashtag e @menzioni** ricorrenti (≥ soglia) sono proposte aggiuntive di parole chiave per il tema che li contiene.

**Metodo brand**: sequenze di maiuscole non a inizio frase (1–3 parole), unione delle varianti di maiuscole (`Veralab`/`VeraLab`), escluse città/paesi/mesi e parole comuni (lista statica piccola + stopword), richiesta ≥10 mention e ≥3 canali (o ≥2 se il progetto ha pochi canali); le mention reali sono contate con `brand_store.match_counts` e le proposte con 0 corrispondenze scartate (come il suggeritore AI). Ordinate per mention.

**API** (nessuna AI, ogni membro per i temi; admin/owner per i brand come il suggeritore AI):
- `POST /projects/{id}/themes/discover` → `{sample, exact, themes:[{name, keywords[], coverage, subthemes:[{name, keywords[], coverage}]}], coverage_total, method:"statistical"}`
- `POST /projects/{id}/brands/discover` → `{sample, brands:[{name, keywords[], mentions, channels}], method:"statistical"}`
Filtri come gli altri pannelli (`exclude_spam`, `exclude_duplicates`). Cache per progetto+versione dati.

**Frontend**: bottone «Scopri temi dai dati» nello stato vuoto e nell'editor dei temi; elenco di proposte con spunta, parole chiave modificabili, copertura, «Aggiungi agli editor» che carica le bozze nell'editor (non salva). Stesso per i brand: bottone «Suggerisci dai dati» accanto a «Suggerisci con AI» (che resta e chiede conferma di costo; quello statistico no). Testi in italiano, vocabolario fisso («Tema», «mention»).

**Fuori ambito**: grafo, topic model, embedding, salvataggio automatico.

**Criteri di verifica**: test sulle funzioni pure (determinismo, soglie, filtro rumore, sottotemi, varianti di maiuscole, 0-match scartati); test endpoint (404 cross-org, nessuna riga `ai_usage`, funziona con AI spenta); prova dal vivo su progetto 91 (< 3 s) e su Test01 77k (< 10 s) con confronto a occhio della qualità.

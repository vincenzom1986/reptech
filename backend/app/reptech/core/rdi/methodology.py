"""Documentazione metodologica (§6.4) generata dal report dell'esecuzione: descrive ciò che è
stato fatto davvero (modelli, preprocessing, configurazioni, uso del training, versioni)."""
from __future__ import annotations

import datetime as dt


def _num(v: float, dec: int = 2) -> str:
    return f"{v:.{dec}f}".replace(".", ",")


def _fmt(v) -> str:
    if isinstance(v, float):
        return _num(v)
    return "" if v is None else str(v)


def _table(rows: list[dict], cols: list[str] | dict[str, str] | None = None) -> str:
    """`cols`: elenco di chiavi, oppure chiave → intestazione leggibile."""
    if not rows:
        return "_(nessuna)_\n"
    if cols is None:     # unione delle chiavi, in ordine di comparsa: le alternative LLM hanno parametri propri
        cols = list(dict.fromkeys(k for row in rows for k in row))
    heads = list(cols.values()) if isinstance(cols, dict) else cols
    out = ["| " + " | ".join(heads) + " |", "|" + "---|" * len(heads)]
    for r in rows:
        # «|» o a capo dentro una cella spezzerebbero la tabella (nel .md e nel PDF)
        out.append("| " + " | ".join(_fmt(r.get(c)).replace("|", "/").replace("\n", " ") for c in cols) + " |")
    return "\n".join(out) + "\n"


def _present(rows: list[dict], cols: dict[str, str]) -> dict[str, str]:
    return {k: v for k, v in cols.items() if any(r.get(k) is not None for r in rows)}


def _pairs(d) -> str:
    """Un dizionario in parole: «soglia locale 0,70, esempi 12» invece di {'soglia_locale': 0.7, …}."""
    if not isinstance(d, dict):
        return _fmt(d)
    return ", ".join(f"{str(k).replace('_', ' ')} {_fmt(v)}" for k, v in d.items() if v is not None) or "nessuno"


def _columns(d) -> str:
    return ", ".join(f"`{v}`" for v in d.values() if v) if isinstance(d, dict) else _fmt(d)


_LOCAL = {
    "sentiment": "Il modello locale è una regressione logistica. Impara dagli esempi del training quali parole e quali "
                 "significati accompagnano ciascuna etichetta (`positivo`, `negativo`, `neutro`). Gli esempi delle "
                 "etichette più rare pesano di più, così il modello non tende verso quella più frequente. Ogni post "
                 "riceve una sola etichetta, la più probabile.",
    "topic": "Il modello locale è fatto di tanti classificatori logistici, uno per ogni topic presente nel training. "
             "Ciascuno calcola la probabilità che il post parli del suo topic. Il topic si assegna se la probabilità "
             "supera una soglia, scelta topic per topic in modo da fare meno errori possibile (Hamming Loss). Un post "
             "in cui nessun topic supera la soglia resta vuoto (`\"\"`). Se in validazione conviene, al posto del "
             "vuoto si assegna il topic più probabile (parametro `fallback_top1`).",
}
_LLM = {
    "sentiment": "Il modello linguistico riceve i criteri del §3: guardare il significato complessivo e il giudizio "
                 "verso intermediario, prodotto, servizio o esperienza, riconoscere negazioni, frasi implicite, "
                 "ironia e sarcasmo. Insieme ai post da classificare riceve i post più simili del training, con la "
                 "loro etichetta. Il criterio da seguire è quello di questi esempi. Si accetta solo una risposta con "
                 "un'etichetta ammessa per ogni post.",
    "topic": "Il modello linguistico riceve la tassonomia completa (nomi, gerarchia, descrizioni), le regole del §4 e i "
             "post più simili del training con i loro topic. Se il training mostra un'abitudine chiara nell'uso dei "
             "Macro-topic senza propagazione, le istruzioni la riportano con i conteggi. Le etichette che non sono "
             "nella tassonomia si scartano.",
}
_MIX = {
    "sentiment": " I due motori si combinano così: vale l'etichetta del modello linguistico, a meno che il modello "
                 "locale dica il contrario con una probabilità superiore alla soglia indicata nei parametri.",
    "topic": " I due motori si combinano così: il punteggio di un topic è peso LLM × (1 se il modello linguistico lo "
             "indica, altrimenti 0) + (1 − peso) × probabilità del modello locale. Il topic si assegna se il "
             "punteggio supera la soglia indicata nei parametri.",
}


_API_PROVIDERS = ("azure", "openai", "cohere", "mistral", "gemini", "vertex_ai", "bedrock")


def _embedding_text(model: str | None) -> str:
    """Descrizione dell'embedding secondo dove gira davvero: servizio via API o modello locale."""
    if not model:
        return "nessun embedding (solo TF-IDF)"
    if model.split("/", 1)[0] in _API_PROVIDERS:
        where = ("servizio Azure AI Foundry, deployment dichiarato in zona UE" if model.startswith("azure/")
                 else "servizio esterno via API")
        return f"embedding di frase multilingue `{model}` ({where}; vettori normalizzati)"
    return (f"embedding di frase multilingue `{model}` (modello locale sentence-transformers, eseguito "
            "nell'ambiente di elaborazione; vettori normalizzati)")


def _engine_text(engine: str, task: str) -> str:
    note = ("\n\nQuando il modello linguistico viene valutato su un post del training, quel post non è tra gli esempi "
            "che riceve. Se per un post non arriva una risposta valida, vale quella del modello locale.")
    if engine.startswith("llm+locale"):
        return _LLM[task] + _MIX[task] + note + "\n"
    if engine.startswith("llm:"):
        return _LLM[task] + note + "\n"
    return _LOCAL[task] + "\n"


def _llm_used(cfg: dict) -> bool:
    return bool(cfg.get("llm_model")) or str(cfg.get("embedding_model") or "").split("/", 1)[0] in _API_PROVIDERS


def _repro_note(cfg: dict) -> str:
    if not _llm_used(cfg):
        return "; la ripetizione con gli stessi file e le stesse versioni dà gli stessi risultati"
    return ("; la parte locale si ripete esattamente, quella che usa servizi via API (modello linguistico, "
            "embedding) può cambiare di poco")


def review_section(rv: dict) -> str:
    """Sezione «Revisione umana». `rv` = {"version": "corrected"|"model", "tasks": {task: {label, criterion,
    found, reviewed, corrected, others}}, "rows": [correzioni]} (lo prepara app.reptech.rdi_review.review_doc):
    «rivisti»/«corretti» contano solo i casi incerti, `others` le decisioni su post non segnalati."""
    L: list[str] = []
    a = L.append
    a("## Revisione umana\n")
    if rv["version"] == "model":
        a("Versione consegnata: **solo modello**. I file sono gli output dei modelli senza interventi umani. "
          "Non ci sono correzioni; i casi incerti individuati sono riportati per trasparenza.\n")
    elif not rv["rows"] and not any(t["reviewed"] or t.get("others") for t in rv["tasks"].values()):
        a("Versione consegnata: **con correzioni**, ma **nessun caso è stato rivisto** e non ci sono "
          "correzioni: i file coincidono con gli output dei modelli. I casi incerti individuati sono riportati "
          "per trasparenza.\n")
    else:
        a("Versione consegnata: **con correzioni**. Dopo l'elaborazione una persona ha rivisto i casi che i "
          "modelli segnalavano come incerti, con gli elementi usati dai modelli (probabilità, soglie, verdetto "
          "dell'LLM, post simili del training). Le decisioni sono applicate ai file consegnati; gli output dei "
          "modelli restano conservati senza modifiche. Una conferma della scelta del modello conta fra i casi "
          "rivisti ma non è una correzione.\n")
    a(_table([{"task": t["label"], "criterio": t["criterion"], "casi incerti": t["found"],
               "rivisti": t["reviewed"], "corretti": t["corrected"],
               "decisioni su altri post": t.get("others", 0)} for t in rv["tasks"].values()],
             ["task", "criterio", "casi incerti", "rivisti", "corretti", "decisioni su altri post"]))
    if rv["version"] == "model" or not rv["rows"] and not any(
            t["reviewed"] or t.get("others") for t in rv["tasks"].values()):
        a("Tutti i post sono rimasti come deciso dai modelli.\n")
        return "\n".join(L)
    a("### Registro delle correzioni\n")
    a(_table([{"task": r["task_label"], "id": r["post_id"], "modello": r["model_label"],
               "corretto": r["value_label"], "motivazione": r.get("note") or "", "chi": r.get("decided_by") or "",
               "quando": r.get("created_at") or ""} for r in rv["rows"]],
             ["task", "id", "modello", "corretto", "motivazione", "chi", "quando"]))
    left = sum(max(0, t["found"] - t["reviewed"]) for t in rv["tasks"].values())
    a(f"Ci sono {left} post fra i casi incerti non rivisti: sono rimasti come deciso dai modelli, come tutti "
      "i post non segnalati.\n")
    return "\n".join(L)


def _estimate_text(task: dict) -> str:
    e = task.get("stima_prudente")
    if not e:
        return ""
    return (f"Punti stimati: **{_fmt(float(task.get('punti_cv') or 0))}**. Con una stima più prudente, in cui il metodo "
            f"si sceglie ogni volta senza guardare i post su cui viene misurato, i punti sono "
            f"**{_fmt(float(e['punti']))}**.\n")


def _sentiment_detail(s: dict) -> str:
    d = s.get("dettaglio")
    if not d:
        return ""
    conf, per = d["confusione"], d["per_classe"]
    rows = [{"v": g, **conf[g], "recall": per[g]["recall"], "precision": per[g]["precision"]} for g in conf]
    return ("### Dove sbaglia\n\nLa tabella riguarda i post del training, giudicati senza che il motore li avesse già visti. "
            "Ogni riga è l'etichetta della Banca, ogni colonna quella del motore. Recall: quanti post di quella "
            "etichetta sono stati trovati. Precision: quante volte l'etichetta assegnata è giusta.\n\n"
            + _table(rows, {"v": "etichetta della Banca", **{c: f"detto {c}" for c in conf}, "recall": "recall %",
                            "precision": "precision %"}))


def _topic_detail(t: dict) -> str:
    rows = (t.get("dettaglio") or {}).get("per_topic")
    if not rows:
        return ""
    few = [r["topic"] for r in rows if r["supporto"] < 5]
    return ("### Risultati topic per topic\n\nAnche questi numeri vengono dai post del training giudicati senza averli già "
            "visti. I topic con più errori sono in alto.\n\n"
            + _table(rows, {"topic": "topic", "supporto": "post", "trovati": "trovati", "mancati": "mancati",
                            "in_piu": "in più", "precision": "precision %", "recall": "recall %", "f1": "F1 %"})
            + (f"\nCon meno di 5 post la misura dice poco: {', '.join(few)}.\n" if few else ""))


def _stability_text(m: dict) -> str:
    st = m.get("stabilita")
    if not st:
        return ""
    if not st.get("prove"):
        return "### Stabilità\n\nIl metodo scelto dà sempre gli stessi gruppi: non dipende da numeri casuali.\n"
    rows = [{"p": "modello scelto", **(st.get("scelto") or {})}] + [{**r, "p": f"seed {r['seed']}"} for r in st["prove"]]
    return ("### Stabilità\n\nIl metodo parte da numeri casuali, fissati dal seed. Per capire quanto contano, i gruppi sono "
            "stati rifatti con altri seed. «Accordo» vale 1 se i gruppi sono identici a quelli del modello scelto e 0 se la "
            "somiglianza è dovuta al caso (Adjusted Rand Index, sui post che stanno in un gruppo in entrambe le "
            "prove). È solo un controllo: la consegna non cambia.\n\n"
            + _table(rows, {"p": "prova", "topic": "topic", "outlier": "outlier", "punti": "punti stimati",
                            "ari": "accordo"}))


_SENT_COLS = {"motore": "motore", "feature": "testo", "C": "C", "esempi": "esempi", "soglia_locale": "soglia locale",
              "neg_precision": "precision negativi", "neg_recall": "recall negativi", "macro_f1": "F1 macro",
              "accuracy": "risposte giuste", "punti_cv": "punti"}
_TOPIC_COLS = {"motore": "motore", "feature": "testo", "C": "C", "fallback_top1": "fallback_top1", "esempi": "esempi",
               "peso_llm": "peso LLM", "soglia": "soglia", "hamming_loss": "Hamming Loss",
               "misclassification_rate": "post con errori", "unclassified_rate_su_golden_con_topic": "vuoti con topic",
               "unclassified_rate": "vuoti in totale", "punti_cv": "punti"}
_TM_COLS = {"metodo": "metodo", "min_topic_size": "gruppo minimo", "k": "k", "parole": "parole", "topic": "topic",
            "outlier": "outlier", "coherence_cv": "C_v", "coherence_npmi": "NPMI", "diversity_pct": "diversity %",
            "punti": "punti"}


# Riassunto delle istruzioni (§6.4). Se cambiano i testi in llm.py va riletto: un test controlla i punti citati.
_INSTRUCTIONS = {
    "sentiment": "**Sentiment.** Assegnare una sola etichetta fra positivo, negativo e neutro. Guardare il significato "
                 "dell'intero post e il giudizio su intermediario, prodotto, servizio o esperienza, non le singole parole. "
                 "Considerare frasi implicite, negazioni, ironia e sarcasmo. Seguire il criterio degli esempi del training.",
    "topic": "**Topic analysis.** Assegnare da zero a cinque topic, solo fra quelli della tassonomia, che il modello riceve "
             "con gerarchia e descrizioni. Indicare tutti i topic presenti nel testo e nessuno soltanto plausibile. "
             "Riconoscere sinonimi e parafrasi. Se nessun topic è adatto, lasciare vuoto.",
    "nomi_topic": "**Nomi del topic modeling.** Dare a ogni topic un nome italiano di 2-6 parole, partendo solo dalle "
                  "parole chiave e senza aggiungere altri concetti. I nomi devono essere tutti diversi.",
    "motivazioni_revisione": "**Motivazioni per la revisione.** Spiegare in al più 30 parole perché un caso è dubbio. "
                             "Servono a chi rivede e non cambiano le risposte.",
}


def _instructions_text(prompts: dict) -> str:
    """Che cosa si chiede al modello, in breve: i testi completi stanno in report.json."""
    lines = [f"- {_INSTRUCTIONS[k]}" for k in prompts if k in _INSTRUCTIONS]
    if not lines:
        return ""
    usage = [x for x in str(prompts.get("topic", "")).splitlines() if x.startswith("- «") and "nel training, su " in x]
    if usage:
        lines.append("- **Uso dei Macro-topic.** Le istruzioni riportano anche l'abitudine osservata nel training. "
                     + " ".join(x[2:] for x in usage))
    return ("### Istruzioni date al modello\n\nIl modello riceve istruzioni in italiano e risponde in un formato fisso, "
            "controllato dal programma.\n\n" + "\n".join(lines) + "\n\nI testi completi sono conservati nel report "
            "dell'elaborazione (`report.json`).\n")


def _failed(task: dict) -> str:
    return f"> Il task è fallito ({task['errore']}): è stato usato il ripiego dichiarato.\n" if task.get("errore") else ""


def render(rep, llm_info: dict | None = None, review: dict | None = None) -> str:
    r = rep if isinstance(rep, dict) else rep.__dict__
    s, t, m = (r["tasks"].get(k, {}) for k in ("sentiment", "topic_analysis", "topic_modeling"))
    cfg = r["config"]
    when = dt.datetime.fromtimestamp(r["started_at"]).strftime("%d/%m/%Y %H:%M")
    L: list[str] = []
    a = L.append
    a("# Prova RDI: documentazione metodologica\n")
    a(f"Elaborazione del {when}, durata {_fmt(r['seconds'])} secondi. Controlli sui file consegnati: "
      f"**{'superati' if all(v['ok'] for v in r['validation']) else 'NON superati'}**.\n")
    a("## Dati ricevuti\n")
    a(_table([{"file": k, "nome": v["nome"], "impronta SHA-256 (prime 16 cifre)": v["sha256"]}
              for k, v in r["inputs"].items()]))
    d = r["data"]
    a(f"\nIl training set contiene {d['train']['righe']} post. Le etichette di sentiment sono: "
      f"{_pairs(d['train']['sentiment'])}. I post senza topic sono {d['train']['senza_topic']}.\n")
    a(f"Il dataset di test contiene {d['test']['righe']} post. Gli identificativi sono riportati come li abbiamo "
      "ricevuti. Nessun post è stato tolto, duplicato o rinumerato.\n")
    tx = r["taxonomy"]
    a(f"La tassonomia contiene {tx['topic']} topic: {tx['macro_topic']} Macro-topic e {tx['specificazioni']} "
      f"Specificazioni, di cui {tx['con_propagazione']} con propagazione.\n")
    a(f"Colonne lette nel training: {_columns(d['train']['colonne'])}. Nel test: {_columns(d['test']['colonne'])}.\n")
    if d["train"]["avvisi"] or d["test"]["avvisi"] or tx["avvisi"]:
        a("Anomalie trovate nei file, segnalate e non corrette:\n")
        for w in tx["avvisi"] + d["train"]["avvisi"] + d["test"]["avvisi"]:
            a(f"- {w}")
        a("\n")
    a("## Come abbiamo lavorato\n")
    a("**Uso dei dati (§2).** Sentiment e topic analysis imparano solo dal training set. Il dataset di test serve solo a "
      "produrre le risposte finali. Il topic modeling usa i testi del test, senza alcuna etichetta.\n")
    a("**Scelta del metodo.** Per ogni task proviamo più metodi sul training e teniamo quello con più punti, calcolati "
      "con le tabelle dell'Allegato B.2. I modelli locali sono valutati con una validazione incrociata, di norma a 5 "
      "gruppi: il modello impara da quattro gruppi e risponde sul quinto, a turno. Per il sentiment contano Precision "
      "e Recall sui negativi e F1 macro. Per la topic analysis contano il Misclassification Rate, misurato con la "
      "Hamming Loss, e l'Unclassified Rate.\n")
    a("**Dal testo ai numeri.** I testi diventano numeri in due modi: con TF-IDF (parole singole, coppie di parole e "
      f"sequenze di 3-5 caratteri) e con {_embedding_text(cfg['embedding_model'])}. Il testo non viene ripulito; le "
      "maiuscole si ignorano solo nel conteggio TF-IDF.\n")
    emb = (r.get("environment") or {}).get("embedding")
    if emb:
        a(f"Impronta SHA-256 degli embedding usati (prime 16 cifre): training `{emb['sha256_train']}`, test "
          f"`{emb['sha256_test']}`.\n")
    a(f"**Ripetibilità.** Il seed è {cfg['seed']} per i gruppi di validazione, UMAP e NMF{_repro_note(cfg)}.\n")

    a("## Task 1: sentiment analysis\n")
    a(f"Motore scelto: **{s.get('motore')}**. Parametri: {_pairs(s.get('parametri'))}.\n")
    a(_failed(s))
    a(_engine_text(s.get("motore", ""), "sentiment"))
    a(_estimate_text(s))
    if s.get("candidati"):
        a("### Metodi provati\n\nMisure in percentuale, calcolate sul training.\n")
        a(_table(s["candidati"], _present(s["candidati"], _SENT_COLS)))
    a(_sentiment_detail(s))
    if s.get("note"):
        a("Note: " + "; ".join(s["note"]) + "\n")

    a("## Task 2: topic analysis\n")
    a(f"Motore scelto: **{t.get('motore')}**. Parametri: {_pairs(t.get('parametri'))}.\n")
    a(_failed(t))
    a(_engine_text(t.get("motore", ""), "topic"))
    a("Qualunque sia il motore, alla fine si applicano sempre le regole del §4:\n")
    a("- sono ammessi solo i nomi della tassonomia;\n"
      "- una Specificazione con `propagazione = true` porta con sé il suo `parent_is_a`, anche a catena; il contrario "
      "non vale;\n"
      "- nessun topic compare due volte;\n"
      "- i topic sono al massimo 5, compresi i Macro-topic aggiunti; se sono di più si tolgono i meno probabili, "
      "insieme ai genitori che porterebbero.\n")
    a(_estimate_text(t))
    if t.get("candidati"):
        a("### Metodi provati\n\nMisure in percentuale, calcolate sul training. «Vuoti con topic» sono i post lasciati "
          "senza topic che invece ne avevano uno.\n")
        a(_table(t["candidati"], _present(t["candidati"], _TOPIC_COLS)))
    a(_topic_detail(t))
    if t.get("note"):
        a("Note: " + "; ".join(t["note"]) + "\n")
    a(f"Nel test {t.get('test_senza_topic')} post sono senza topic. In media ogni post ha "
      f"{_fmt(t.get('topic_medi_test'))} topic.\n")

    a("## Task 3: topic modeling\n")
    a(f"Metodo scelto: **{m.get('metodo')}**. Parametri: {_pairs(m.get('parametri'))}. Ha trovato "
      f"**{m.get('numero_topic')}** topic. I post fuori da ogni topic (`-1`) sono {m.get('outlier')}.\n")
    a(_failed(m))
    a("Abbiamo provato due metodi, BERTopic e NMF, ciascuno con più configurazioni e più modi di scegliere le parole "
      "chiave. Teniamo la combinazione con più punti stimati.\n")
    a("NMF parte dai conteggi TF-IDF dei testi, senza le parole vuote italiane, e li scompone in componenti: ogni "
      "componente è un topic.\n" if str(m.get("metodo", "")).startswith("nmf") else
      "BERTopic lavora in tre passaggi. Trasforma i testi in embedding. Li riduce a 5 dimensioni con UMAP (distanza "
      "coseno). Cerca le zone più fitte con HDBSCAN: ogni zona è un topic. Le parole tipiche di ogni topic si "
      "calcolano con c-TF-IDF, senza le parole vuote italiane.\n")
    a("Le parole chiave, al massimo 10, sono scelte solo tra quelle trovate dal metodo. Nessuna è aggiunta a mano. Due "
      "topic con le stesse tre parole principali vengono uniti. La numerazione parte da 0, dal topic con più post.\n")
    named = str((m.get("parametri") or {}).get("nomi", "")).startswith("llm:")
    a(f"Regola di assegnazione: {m.get('regola_assegnazione')}. Il nome del topic è "
      f"{'proposto da un modello linguistico che legge solo le parole chiave' if named else 'formato dalle prime tre parole chiave'}.\n")
    if m.get("qualita"):
        q = m["qualita"]
        a(f"Qualità stimata sulle prime 10 parole: coherence {q.get('coherence_misura', 'npmi')} "
          f"{_fmt(q.get('coherence_cv', q.get('coherence_npmi')))}, NPMI {_fmt(q.get('coherence_npmi'))}, "
          f"diversity {_fmt(q.get('diversity_pct'))}%.\n")
    if m.get("topic"):
        a("### Topic trovati\n")
        a(_table([{"id": x["topic_id"], "nome": x["nome"], "post": x["documenti"],
                   "parole chiave": ", ".join(x["parole"])} for x in m["topic"]]))
    if m.get("alternative"):
        a("### Metodi provati\n")
        a(_table(m["alternative"], _present(m["alternative"], _TM_COLS)))
    if (m.get("scelta") or {}).get("testo"):
        a(f"**Perché questo metodo.** {m['scelta']['testo']}\n")
    a(_stability_text(m))

    if review:
        a(review_section(review))
    a("## Controlli sui file consegnati (§7)\n")
    a(_table([{"file": v["file"], "esito": "OK" if v["ok"] else "ERRORI", "errori": "; ".join(v["errori"][:5]) or "nessuno",
               "contenuto": _pairs({k: f"({_pairs(x)})" if isinstance(x, dict) else x for k, x in (v["stat"] or {}).items()})}
              for v in r["validation"]]))
    if llm_info:
        a("## Modello linguistico\n")
        a(_table([{"voce": str(k).replace("_", " "), "valore": _pairs(v) if isinstance(v, dict) else "no" if v is None else v}
                  for k, v in llm_info.items() if k != "prompts"]))
        a(_instructions_text(llm_info.get("prompts") or {}))
    return "\n".join(x for x in L if x != "")

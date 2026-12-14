"""Documentazione metodologica (§6.4) generata dal report dell'esecuzione: descrive ciò che è
stato fatto davvero (modelli, preprocessing, configurazioni, uso del training, versioni)."""
from __future__ import annotations

import datetime as dt


def _fmt(v) -> str:
    if isinstance(v, float):
        return f"{v:.2f}"
    return "" if v is None else str(v)


def _table(rows: list[dict], cols: list[str] | None = None) -> str:
    if not rows:
        return "_(nessuna)_\n"
    if cols is None:     # unione delle chiavi, in ordine di comparsa: le alternative LLM hanno parametri propri
        cols = list(dict.fromkeys(k for row in rows for k in row))
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in rows:
        # «|» o a capo dentro una cella spezzerebbero la tabella (nel .md e nel PDF)
        out.append("| " + " | ".join(_fmt(r.get(c)).replace("|", "/").replace("\n", " ") for c in cols) + " |")
    return "\n".join(out) + "\n"


_LOCAL = {
    "sentiment": "Regressione logistica multinomiale con pesi di classe bilanciati sulle tre etichette `positivo`, "
                 "`negativo`, `neutro` apprese dal training set: il modello impara dagli esempi etichettati il "
                 "criterio di classificazione, comprese negazioni, formulazioni implicite e ironia nella misura in "
                 "cui gli esempi le contengono. Ogni post riceve esattamente un'etichetta (classe più probabile).",
    "topic": "Classificazione multi-label: un classificatore logistico per ciascun topic della tassonomia presente "
             "nel training, con soglia di decisione propria scelta per minimizzare gli errori etichetta per "
             "etichetta (Hamming Loss) sulle predizioni fuori-fold. Si assegnano tutti i topic sopra soglia; un "
             "post senza topic sopra soglia resta con insieme vuoto (`\"\"`), salvo la regola facoltativa del topic "
             "più probabile se la validazione la premia (parametro `fallback_top1`).",
}
_LLM = {
    "sentiment": "Modello linguistico con istruzioni che riportano i criteri del §3 (significato complessivo, "
                 "giudizio verso intermediario/prodotto/servizio/esperienza, formulazioni implicite, negazioni, "
                 "ironia e sarcasmo) e, per ogni lotto di post, i casi più simili del training set con la loro "
                 "etichetta (scelti per similarità degli embedding): il criterio è quello degli esempi annotati. "
                 "Temperatura 0; risposta JSON validata (un'etichetta ammessa per post).",
    "topic": "Modello linguistico con la tassonomia completa (denominazioni, gerarchia, descrizioni), le regole del "
             "§4 e, per ogni lotto, i casi più simili del training set con i loro topic. Temperatura 0; risposta "
             "JSON validata: le etichette non presenti nella tassonomia sono scartate.",
}
_MIX = {
    "sentiment": " Combinazione con il motore locale: vale l'etichetta dell'LLM, salvo che il classificatore "
                 "locale sia più sicuro della soglia indicata nei parametri e in disaccordo.",
    "topic": " Combinazione con il motore locale: punteggio per topic = peso LLM × (topic indicato dall'LLM) + "
             "(1 − peso) × probabilità del classificatore locale, assegnato sopra la soglia indicata nei parametri.",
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
    note = (" Sul training ogni post è stato valutato senza sé stesso tra gli esempi (leave-one-out), così le "
            "metriche sono confrontabili con la validazione incrociata dei motori locali. I post senza risposta "
            "valida dopo i tentativi ricevono la predizione del motore locale.")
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
            "embedding) può variare leggermente: vedi «Riproducibilità»")


def _repro_command(cfg: dict) -> str:
    c = ["python -m app.reptech.rdi_cli run --train <training> --test <test> --taxonomy <tassonomia.json> "
         "--out <cartella>"]
    c.append(f"--embedding {cfg['embedding_model']}" if cfg.get("embedding_model") else "--no-embedding")
    if cfg.get("llm_model"):
        c.append(f"--llm-model {cfg['llm_model']}")
    for key, opt in (("sentiment_engine", "--sentiment-engine"), ("topic_engine", "--topic-engine")):
        if cfg.get(key) and cfg[key] != "auto":
            c.append(f"{opt} {cfg[key]}")
    if cfg.get("unclassified_mode") and cfg["unclassified_mode"] != "gold_positive":
        c.append(f"--unclassified-mode {cfg['unclassified_mode']}")
    c.append(f"--seed {cfg['seed']}")
    return " ".join(c)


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


def render(rep, llm_info: dict | None = None, review: dict | None = None) -> str:
    r = rep if isinstance(rep, dict) else rep.__dict__
    s, t, m = (r["tasks"].get(k, {}) for k in ("sentiment", "topic_analysis", "topic_modeling"))
    cfg, env = r["config"], r["environment"]
    when = dt.datetime.fromtimestamp(r["started_at"]).strftime("%d/%m/%Y %H:%M")
    L: list[str] = []
    a = L.append
    a("# Prova RDI — documentazione metodologica\n")
    a(f"Esecuzione del {when}, durata {r['seconds']} s. Esito dei controlli preliminari: "
      f"**{'superati' if all(v['ok'] for v in r['validation']) else 'NON superati'}**.\n")
    a("## Dati in ingresso\n")
    a(_table([{"file": k, "nome": v["nome"], "sha256 (16)": v["sha256"]} for k, v in r["inputs"].items()]))
    d = r["data"]
    a(f"\nTraining set: {d['train']['righe']} post (colonne usate: {d['train']['colonne']}); distribuzione "
      f"del sentiment {d['train']['sentiment']}; {d['train']['senza_topic']} post senza topic.  ")
    a(f"Dataset di test: {d['test']['righe']} post (colonne usate: {d['test']['colonne']}). Gli identificativi "
      "sono riportati senza alcuna modifica; nessun post è eliminato, duplicato o rinumerato.  ")
    tx = r["taxonomy"]
    a(f"Tassonomia: {tx['topic']} topic ({tx['macro_topic']} Macro-topic, {tx['specificazioni']} "
      f"Specificazioni, {tx['con_propagazione']} con propagazione).\n")
    if d["train"]["avvisi"] or d["test"]["avvisi"] or tx["avvisi"]:
        a("Anomalie rilevate in ingresso (segnalate, non corrette):\n")
        for w in tx["avvisi"] + d["train"]["avvisi"] + d["test"]["avvisi"]:
            a(f"- {w}")
        a("")
    a("## Impostazione generale\n")
    a("- **Uso dei dati (§2).** Sentiment e topic analysis sono addestrati e configurati SOLO sul training set, "
      "con validazione incrociata a 5 fold; il dataset di test serve solo a produrre le predizioni finali. "
      "Il topic modeling è stimato sui testi del test, senza alcuna etichetta.")
    a("- **Scelta della configurazione.** Per ogni task si provano poche alternative e si tiene quella con il "
      "punteggio più alto, stimato in validazione incrociata con le tabelle di conversione metrica→punti "
      "dell'All. B.2 (sentiment: Precision e Recall sui negativi, F1 macro; topic analysis: Misclassification "
      "Rate misurato con la Hamming Loss e Unclassified Rate).")
    a(f"- **Rappresentazione dei testi.** TF-IDF su parole (1-2 grammi) e caratteri (3-5 grammi) e/o "
      f"{_embedding_text(cfg['embedding_model'])}. Nessuna pulizia distruttiva del testo: minuscole solo nella "
      "vettorizzazione.")
    a(f"- **Riproducibilità.** Seed {cfg['seed']} per fold, UMAP e NMF; il comando e le versioni sono in fondo"
      f"{_repro_note(cfg)}.\n")

    a("## Task 1 — Sentiment Analysis\n")
    a(f"Motore scelto: **{s.get('motore')}**, parametri {s.get('parametri')}.\n")
    if s.get("errore"):
        a(f"> Il task è fallito ({s['errore']}): è stato usato il ripiego dichiarato.\n")
    a(_engine_text(s.get("motore", ""), "sentiment"))
    if s.get("candidati"):
        a("Alternative valutate (metriche fuori-fold sul training, in %):\n")
        params = ("motore", "punti_cv", "feature", "C", "esempi", "soglia_locale")
        present = list(dict.fromkeys(k for row in s["candidati"] for k in row))
        a(_table(s["candidati"], [c for c in params if c in present] + [c for c in present if c not in params]))
    if s.get("note"):
        a("Note: " + "; ".join(s["note"]) + "\n")

    a("## Task 2 — Topic Analysis\n")
    a(f"Motore scelto: **{t.get('motore')}**, parametri {t.get('parametri')}.\n")
    if t.get("errore"):
        a(f"> Il task è fallito ({t['errore']}): è stato usato il ripiego dichiarato.\n")
    a(_engine_text(t.get("motore", ""), "topic"))
    a("Post-elaborazione deterministica secondo il §4, qualunque sia il motore: "
      "solo denominazioni della tassonomia, propagazione al `parent_is_a` per le Specificazioni con "
      "`propagazione = true` (anche a catena), nessuna propagazione verso il basso, nessun duplicato, al massimo "
      "5 etichette compresi i Macro-topic aggiunti (in caso di eccedenza si scartano i candidati meno probabili "
      "insieme ai genitori che porterebbero).\n")
    if t.get("candidati"):
        a("Alternative valutate (metriche fuori-fold sul training, in %):\n")
        keep = ("motore", "punti_cv", "feature", "C", "fallback_top1", "esempi", "peso_llm", "soglia",
                "hamming_loss", "misclassification_rate", "unclassified_rate",
                "unclassified_rate_su_golden_con_topic", "micro_f1")
        present = {k for row in t["candidati"] for k in row}
        a(_table(t["candidati"], [c for c in keep if c in present]))
    if t.get("note"):
        a("Note: " + "; ".join(t["note"]) + "\n")
    a(f"Sul test: {t.get('test_senza_topic')} post senza topic, {t.get('topic_medi_test')} topic per post in media.\n")

    a("## Task 3 — Topic Modeling\n")
    a(f"Metodo: **{m.get('metodo')}**, parametri {m.get('parametri')}. Numero di topic individuati: "
      f"**{m.get('numero_topic')}**; post outlier (`-1`): {m.get('outlier')}.\n")
    if m.get("errore"):
        a(f"> Il task è fallito ({m['errore']}): è stato usato il ripiego dichiarato.\n")
    a("Sono messi in gara due metodi, ciascuno con più configurazioni e più modi di scegliere le parole chiave, e "
      "si tiene la combinazione con più punti stimati (tabella delle alternative qui sotto). "
      + ("Pipeline NMF: TF-IDF dei testi del test con stopword italiane → fattorizzazione NMF; ogni componente è "
         "un topic. " if str(m.get("metodo", "")).startswith("nmf") else
         "Pipeline BERTopic: embedding di frase dei testi del test → riduzione UMAP (5 dimensioni, coseno) → "
         "clustering HDBSCAN → rappresentazione c-TF-IDF con stopword italiane. ")
      + "Le parole chiave (fino a 10) sono scelte solo tra i termini più rilevanti del topic prodotti dal metodo, "
      "con la regola indicata sotto, senza aggiunte manuali. "
      "Cluster con le stesse tre parole principali sono fusi; gli id sono rinumerati 0..k-1 per numerosità. "
      f"Regola di assegnazione: {m.get('regola_assegnazione')}. Il nome del topic è "
      f"{'proposto da un modello linguistico a partire dalle sole parole chiave' if str((m.get('parametri') or {}).get('nomi', '')).startswith('llm:') else 'composto dalle prime tre parole chiave'}.\n")
    if m.get("qualita"):
        q = m["qualita"]
        a(f"Qualità interna stimata: coherence {q.get('coherence_misura', 'npmi')} "
          f"{_fmt(q.get('coherence_cv', q.get('coherence_npmi')))}, NPMI {_fmt(q.get('coherence_npmi'))}, "
          f"diversity {_fmt(q.get('diversity_pct'))}% (prime 10 parole).\n")
    if m.get("alternative"):
        a("Alternative valutate:\n")
        a(_table(m["alternative"]))
    if m.get("topic"):
        a("Topic individuati:\n")
        a(_table([{"topic_id": x["topic_id"], "nome": x["nome"], "documenti": x["documenti"],
                   "parole chiave": ", ".join(x["parole"])} for x in m["topic"]]))

    if llm_info:
        a("## Modello linguistico\n")
        for k, v in llm_info.items():
            if k != "prompts":
                a(f"- {k}: {v}")
        for name, p in (llm_info.get("prompts") or {}).items():
            a(f"\nIstruzioni `{name}`:\n\n```\n{p}\n```\n")

    if review:
        a(review_section(review))
    a("## Controlli preliminari (§7)\n")
    a(_table([{"file": v["file"], "esito": "OK" if v["ok"] else "ERRORI", "errori": "; ".join(v["errori"][:5]),
               "dettagli": v["stat"]} for v in r["validation"]]))
    a("## Riproducibilità\n")
    a("```\n" + _repro_command(cfg) + "\n```\n")
    if _llm_used(cfg):
        a("La parte locale è riproducibile esattamente con lo stesso comando, gli stessi file e le stesse versioni. "
          "Le risposte del modello linguistico, pur a temperatura 0, possono variare leggermente fra due "
          "esecuzioni: quelle usate in questo giro sono conservate nel report dell'esecuzione.\n")
    a("Ambiente: " + ", ".join(f"{k} {v}" for k, v in env.items() if v) + ".\n")
    a("## Registro dell'esecuzione\n")
    a("```\n" + "\n".join(r["log"]) + "\n```\n")
    return "\n".join(L)

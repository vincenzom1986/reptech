"""File degli indicatori per l'interscambio flussi (RF-WEB-INTER-OBB-003).

Due flussi mensili — social media e interazioni digitali (§4.2), news database (§4.3) — con una
riga per ente vigilato del Dizionario Enti più una riga di SISTEMA, in Excel (foglio dati +
legenda + informazioni di produzione) e CSV (UTF-8, separatore ";"). Stessi calcoli della
dashboard (`analytics.social`/`analytics.news`): i numeri coincidono con quelli a schermo.

Le finestre di tempo del motore (risposta, reiterazione, esito) sono parametri del progetto: il
flusso social le riporta nel foglio «Informazioni» (`finestra_risposta_giorni`,
`finestra_reiterazione_giorni`, `finestra_esito_giorni`) e nella legenda della colonna
`reiterazioni`. Il CSV contiene solo i dati, come per le altre informazioni di produzione.
"""
from __future__ import annotations

import csv
import io
from collections import defaultdict
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.reptech import analytics as ra
from app.reptech.core.labels import SENTIMENT_CLASSES, score_to_class
from app.reptech.pairs import row_key

KINDS = ("social", "news")
SYSTEM_KEY = "SISTEMA"

_CLASS_COLS = [(f"n_{c.replace(' ', '_')}", f"Contenuti con giudizio '{c}'") for c in SENTIMENT_CLASSES]
# Ripartizione per giudizio dei soli articoli su tematiche di tutela (decisione I20)
_TUTELA_CLASS_COLS = [(f"articoli_tutela_{c.replace(' ', '_')}", f"Articoli su tematiche di tutela con giudizio '{c}'")
                      for c in SENTIMENT_CLASSES]

REITERATION_DESC = "Reiterazioni (stesso utente verso lo stesso ente entro {days} giorni dall'invio precedente)"

# Con i valori predefiniti delle finestre; `social_columns` dà le descrizioni con i valori in uso
SOCIAL_COLUMNS = [
    ("ente", "Chiave dell'ente nel Dizionario Enti (SISTEMA = tutti gli enti)"),
    ("denominazione", "Denominazione dell'ente"),
    ("abi", "Codice ABI"),
    ("categoria", "Classificazione di vigilanza"),
    ("post_utenti", "Post degli utenti verso l'ente"),
    ("post_utenti_privati", "di cui da utenti privati"),
    ("post_espliciti", "Post con menzione esplicita (account dell'ente)"),
    ("post_impliciti", "Post con menzione implicita (ente solo nominato)"),
    ("post_espliciti_privati", "Post con menzione esplicita da utenti privati"),
    ("post_impliciti_privati", "Post con menzione implicita da utenti privati"),
    ("quota_impliciti_pct", "Quota di post impliciti sul totale (%)"),
    ("score_medio_post", "Score di sentiment medio dei post (-1…+1)"),
    ("giudizio_medio_post", "Giudizio corrispondente allo score medio"),
    ("score_medio_privati", "Score medio dei post degli utenti privati"),
    *_CLASS_COLS,
    ("interlocuzioni", "Interlocuzioni (post che manifestano un problema verso l'ente)"),
    ("interlocuzioni_esplicite", "di cui esplicite"),
    ("interlocuzioni_implicite", "di cui implicite"),
    ("reiterazioni", REITERATION_DESC.format(days=7)),
    ("reiterazioni_stesso_argomento", "di cui sullo stesso argomento"),
    ("reiterazioni_pct", "Reiterazioni sul totale delle interlocuzioni (%)"),
    ("esplicite_con_risposta", "Interlocuzioni esplicite con risposta dell'ente"),
    ("esplicite_con_risposta_pct", "Quota di esplicite con risposta, sulle interlocuzioni esplicite (%)"),
    ("interlocuzioni_con_risposta_pct", "Quota di interlocuzioni con risposta, su tutte le interlocuzioni (esplicite e implicite) (%)"),
    ("tempo_medio_prima_risposta_min", "Tempo medio di prima risposta, sulle esplicite con risposta (minuti)"),
    ("tempo_medio_prima_risposta_tutte_min",
     "Tempo medio di prima risposta, su tutte le interlocuzioni con risposta (esplicite e implicite) (minuti)"),
    ("interlocuzioni_con_risposta", "Interlocuzioni (esplicite e implicite) con risposta dell'ente"),
    ("esito_positivo", "Interlocuzioni con esito positivo (risolte), su tutte le interlocuzioni (con o senza risposta dell'ente). "
                       "Senza risposta l'esito positivo può venire anche da un post dell'ente che dichiara la risoluzione "
                       "(vedi «esito_positivo_senza_risposta» nel foglio Informazioni)"),
    ("esito_positivo_con_risposta", "di cui con risposta dell'ente"),
    ("esito_positivo_dopo_reiterazione",
     "Interlocuzioni con esito positivo dopo che l'utente ha dovuto riscrivere: lo stesso utente ha riscritto "
     "allo stesso ente prima del contenuto che dà l'esito, oppure l'interlocuzione è essa stessa una "
     "reiterazione sullo stesso argomento di una precedente (su tutte le interlocuzioni, con o senza risposta "
     "dell'ente; ciascuna conta una volta)"),
    ("esito_positivo_pct", "Quota di esito positivo sulle interlocuzioni con risposta (%)"),
    ("esito_negativo", "Interlocuzioni con esito negativo (problema persistente o riaperto), su tutte le interlocuzioni "
                       "(con o senza risposta dell'ente)"),
    ("esito_negativo_con_risposta", "di cui con risposta dell'ente"),
    ("passate_in_privato", "Interlocuzioni passate in privato: la risposta dell'ente invita a proseguire in privato (DM, e-mail, numero verde)"),
    ("tempo_medio_risoluzione_min",
     "Tempo medio di risoluzione, sulle interlocuzioni con risposta (minuti, dall'apertura all'esito positivo)"),
    ("tempo_medio_intervento_min",
     "Tempo medio di intervento (minuti, dall'interlocuzione al primo post dell'ente che invita a proseguire in "
     "privato o dichiara la risoluzione: la risposta stessa o un post successivo), sulle interlocuzioni con "
     "risposta in cui c'è un intervento"),
    ("tempo_medio_risoluzione_ente_min",
     "Tempo medio di risoluzione dichiarata dall'ente (minuti, dall'interlocuzione al primo post dell'ente che "
     "dichiara la risoluzione; l'invito in privato non conta), sulle interlocuzioni con risposta in cui c'è"),
    ("tempo_medio_conferma_utente_min",
     "Tempo medio di conferma dell'utente (minuti, dall'interlocuzione al primo post successivo dell'utente che "
     "conferma la risoluzione o ringrazia), sulle interlocuzioni con risposta in cui c'è"),
    ("score_medio_interlocuzioni", "Score medio delle interlocuzioni"),
    ("repost_totali", "Repost dei post degli utenti"),
    ("repost_medi", "Repost medi per post, sui post per cui il dato è disponibile"),
    ("post_con_repost_disponibili", "Post degli utenti per cui la fonte fornisce il numero di repost"),
    ("like_totali", "Like dei post degli utenti"),
    ("like_medi", "Like medi per post, sui post per cui il dato è disponibile"),
    ("post_con_like_disponibili", "Post degli utenti per cui la fonte fornisce il numero di like"),
    ("repost_espliciti", "Repost dei post con menzione esplicita"),
    ("like_espliciti", "Like dei post con menzione esplicita"),
    ("repost_impliciti", "Repost dei post con menzione implicita"),
    ("like_impliciti", "Like dei post con menzione implicita"),
    ("repost_espliciti_privati", "Repost dei post con menzione esplicita da utenti privati"),
    ("like_espliciti_privati", "Like dei post con menzione esplicita da utenti privati"),
    ("repost_impliciti_privati", "Repost dei post con menzione implicita da utenti privati"),
    ("like_impliciti_privati", "Like dei post con menzione implicita da utenti privati"),
    ("repost_medi_privati", "Repost medi per post degli utenti privati, sui post per cui il dato è disponibile"),
    ("like_medi_privati", "Like medi per post degli utenti privati, sui post per cui il dato è disponibile"),
    ("repost_interlocuzioni", "Repost delle interlocuzioni"),
    ("like_interlocuzioni", "Like delle interlocuzioni"),
    ("post_ente", "Post pubblicati dagli account dell'ente"),
    ("post_ente_verso_utenti", "di cui inviati a utenti specifici (risposte o citazioni @)"),
    ("post_ente_verso_utenti_pct", "Quota dei post dell'ente inviati a utenti specifici (%)"),
    ("post_ente_risposte_privati", "Risposte dell'ente a post di utenti privati"),
    ("post_ente_senza_repost", "Post dell'ente, repost esclusi"),
    ("post_ente_citazione_utente", "Post dell'ente che citano un utente con menzione esplicita (@)"),
    ("topic_principali", "Ambiti di tutela più trattati nei post (Dizionario Tematico)"),
    ("topic_principali_privati", "Ambiti di tutela più trattati nei post degli utenti privati"),
    ("utenti_distinti", "Utenti distinti che hanno scritto all'ente"),
    ("utenti_con_piu_post", "Utenti con più di un post verso l'ente"),
    ("utenti_verso_piu_enti", "Utenti che hanno scritto a più enti (solo riga SISTEMA)"),
    ("post_medi_per_utente", "Post medi per utente"),
    ("tono_prevalente_interlocuzioni", "Tono prevalente delle interlocuzioni, escluso il neutro (quota %)"),
    ("anomalie", "Anomalie del mese (crescita repentina di interlocuzioni, repost o like)"),
]

def social_columns(windows: dict) -> list[tuple[str, str]]:
    """Colonne del flusso social con le descrizioni riferite alle finestre in uso nel progetto."""
    desc = {"reiterazioni": REITERATION_DESC.format(days=windows["reiteration_window_days"])}
    return [(c, desc.get(c, d)) for c, d in SOCIAL_COLUMNS]


def windows_info(db: Session, project_id: int) -> dict:
    """Finestre di tempo con cui sono state calcolate le interlocuzioni che il file riporta, per il
    foglio «Informazioni». Sono i valori dell'ultimo «Ricalcola», non quelli eventualmente salvati dopo."""
    from app.reptech import params as rp
    used, saved = rp.applied(db, project_id), rp.load(db, project_id)
    note = "valori in uso, applicati dall'ultimo ricalcolo dell'arricchimento"
    if any(saved[k] != used[k] for k in rp.WINDOW_KEYS):       # qui contano solo le finestre
        note = ("il Supervisore ha salvato valori diversi (risposta {response_window_days}, reiterazione "
                "{reiteration_window_days}, esito {resolution_window_days} giorni) non ancora applicati: "
                "serve «Ricalcola»").format(**saved)
    return {"finestra_risposta_giorni": used["response_window_days"],
            "finestra_reiterazione_giorni": used["reiteration_window_days"],
            "finestra_esito_giorni": used["resolution_window_days"],
            "parametri_del_motore": note,
            "stato_dei_dati": rp.pending_text(db, project_id)}


NEWS_COLUMNS = [
    ("ente", "Chiave dell'ente nel Dizionario Enti (SISTEMA = tutti gli enti)"),
    ("denominazione", "Denominazione dell'ente"),
    ("abi", "Codice ABI"),
    ("categoria", "Classificazione di vigilanza"),
    ("articoli", "Articoli di stampa che riguardano l'ente"),
    ("articoli_tutela", "di cui su tematiche di tutela (almeno un ambito del Dizionario Tematico)"),
    ("articoli_tutela_pct", "Quota su tematiche di tutela (%)"),
    ("score_medio", "Score medio degli articoli (-1…+1, una cifra decimale per articolo)"),
    ("score_medio_tutela", "Score medio degli articoli su tematiche di tutela"),
    ("giudizio_medio_tutela", "Giudizio corrispondente allo score medio di tutela"),
    *[(k, d.replace("Contenuti", "Articoli")) for k, d in _CLASS_COLS],
    *_TUTELA_CLASS_COLS,
    ("topic_principali", "Ambiti di tutela più diffusi negli articoli"),
    ("topic_generali_principali", "Topic generali (non supervisionati) più diffusi"),
    ("anomalie", "Anomalie del mese (crescita repentina o virata negativa del sentiment)"),
]


def _topics_str(items: list[dict], names: dict[str, str], n: int = 3) -> str:
    top = [t for t in items if t["topic"] != "__none__"][:n]
    return "; ".join(f"{names.get(t['topic'], t['topic'])} ({t['count']})" for t in top)


def _judgement(score: float | None) -> str | None:
    return score_to_class(max(-1.0, min(1.0, score))) if score is not None else None


SOCIAL_ANOMALY_LABEL = {"interlocutions": "interlocuzioni", "reposts": "repost", "likes": "like"}


def _anomalies_str(anomalies, key) -> str:
    return "; ".join(f"crescita {SOCIAL_ANOMALY_LABEL.get(a['kind'], a['kind'])} ({a['value']} vs {a['baseline']})"
                     for a in anomalies if key == SYSTEM_KEY or a["entity"] == key)


def social_row(rows, inter, key, meta, names, anomalies=(), replies_to_private=None) -> dict:
    s = ra.social(rows, inter, replies_to_private=replies_to_private)
    p, i, e = s["posts"], s["interlocutions"], s["entity_posts"]
    m = meta.get(key, {})
    return {
        "ente": key, "denominazione": m.get("name", "Tutti gli enti" if key == SYSTEM_KEY else key),
        "abi": m.get("abi"), "categoria": m.get("category"),
        "post_utenti": p["total"], "post_utenti_privati": p["private"], "post_espliciti": p["explicit"],
        "post_impliciti": p["implicit"], "quota_impliciti_pct": p["implicit_pct"],
        "post_espliciti_privati": p["explicit_private"], "post_impliciti_privati": p["implicit_private"],
        "score_medio_post": p["avg_score"], "giudizio_medio_post": _judgement(p["avg_score"]),
        "score_medio_privati": p["avg_score_private"],
        **{k: p["sentiment"][c] for (k, _), c in zip(_CLASS_COLS, SENTIMENT_CLASSES)},
        "interlocuzioni": i["total"], "interlocuzioni_esplicite": i["explicit"],
        "interlocuzioni_implicite": i["implicit"], "reiterazioni": i["reiterations"],
        "reiterazioni_stesso_argomento": i["reiterations_same_topic"],
        "reiterazioni_pct": i["reiterations_pct"], "esplicite_con_risposta": i["explicit_answered"],
        "esplicite_con_risposta_pct": i["explicit_answered_pct"],
        "interlocuzioni_con_risposta_pct": i["answered_pct"],
        "tempo_medio_prima_risposta_min": i["avg_first_response_minutes"],
        "tempo_medio_prima_risposta_tutte_min": i["avg_first_response_minutes_all"],
        "interlocuzioni_con_risposta": i["answered"],
        "esito_positivo": i["resolved_all"], "esito_positivo_con_risposta": i["resolved"],
        "esito_positivo_dopo_reiterazione": i["resolved_after_reiteration"],
        "esito_positivo_pct": i["resolved_pct"],
        "esito_negativo": i["outcomes_all"]["negativo"], "esito_negativo_con_risposta": i["outcomes"]["negativo"],
        "passate_in_privato": i["private_handoff"], "tempo_medio_risoluzione_min": i["avg_resolution_minutes"],
        "tempo_medio_intervento_min": i["avg_intervention_minutes"],
        "tempo_medio_risoluzione_ente_min": i["avg_entity_resolution_minutes"],
        "tempo_medio_conferma_utente_min": i["avg_user_confirmation_minutes"],
        "score_medio_interlocuzioni": i["avg_score"],
        "repost_totali": p["popularity"]["all"]["reposts"]["total"], "repost_medi": p["popularity"]["all"]["reposts"]["avg"],
        "post_con_repost_disponibili": p["popularity"]["all"]["reposts"]["available"],
        "like_totali": p["popularity"]["all"]["likes"]["total"], "like_medi": p["popularity"]["all"]["likes"]["avg"],
        "post_con_like_disponibili": p["popularity"]["all"]["likes"]["available"],
        **{f"{w}_{k}": p["popularity"][src][pk]["total"]
           for k, src in (("espliciti", "explicit"), ("impliciti", "implicit"),
                          ("espliciti_privati", "explicit_private"), ("impliciti_privati", "implicit_private"))
           for w, pk in (("repost", "reposts"), ("like", "likes"))},
        "repost_medi_privati": p["popularity"]["private"]["reposts"]["avg"],
        "like_medi_privati": p["popularity"]["private"]["likes"]["avg"],
        "repost_interlocuzioni": i["popularity"]["reposts"]["total"], "like_interlocuzioni": i["popularity"]["likes"]["total"],
        "post_ente": e["total"], "post_ente_verso_utenti": e["to_users"], "post_ente_verso_utenti_pct": e["to_users_pct"],
        "post_ente_risposte_privati": e["replies_to_private"], "post_ente_senza_repost": e["no_repost"],
        "post_ente_citazione_utente": e["citing_users"],
        "topic_principali": _topics_str(p["topics"], names),
        "topic_principali_privati": _topics_str(p["topics_private"], names),
        "utenti_distinti": p["authors"]["users"], "utenti_con_piu_post": p["authors"]["multi_post_users"],
        "utenti_verso_piu_enti": p["authors"]["multi_entity_users"] if key == SYSTEM_KEY else None,
        "post_medi_per_utente": p["authors"]["avg_posts_per_user"],
        "tono_prevalente_interlocuzioni": next((f"{t['label']} ({t['pct']}%)" for t in i["tones"]
                                                if t["tone"] != "neutro"), None),
        "anomalie": _anomalies_str(anomalies, key),
    }


def news_row(rows, key, meta, names, general, anomalies) -> dict:
    d = ra.news(rows, general)
    t = d["totals"]
    m = meta.get(key, {})
    split = {s["class"]: s["count"] for s in d["sentiment"]}
    return {
        "ente": key, "denominazione": m.get("name", "Tutti gli enti" if key == SYSTEM_KEY else key),
        "abi": m.get("abi"), "categoria": m.get("category"),
        "articoli": t["articles"], "articoli_tutela": t["tutela"], "articoli_tutela_pct": t["tutela_pct"],
        "score_medio": t["avg_score"], "score_medio_tutela": t["avg_score_tutela"],
        "giudizio_medio_tutela": _judgement(t["avg_score_tutela"]),
        **{k: split.get(c, 0) for (k, _), c in zip(_CLASS_COLS, SENTIMENT_CLASSES)},
        **{k: t["sentiment_tutela"][c] for (k, _), c in zip(_TUTELA_CLASS_COLS, SENTIMENT_CLASSES)},
        "topic_principali": _topics_str(d["ambiti"], names),
        "topic_generali_principali": "; ".join(f"{g['label']} ({g['count']})" for g in d["general"][:3]),
        "anomalie": "; ".join(f"{'crescita articoli' if a['kind'] == 'volume' else 'virata negativa'} "
                              f"({a['value']} vs {a['baseline']})" for a in anomalies
                              if key == SYSTEM_KEY or a["entity"] == key),
    }


def build(db: Session, project_id: int, kind: str, month: str) -> tuple[list[tuple[str, str]], list[dict], dict]:
    """(colonne, righe, informazioni di produzione) del flusso `kind` per il mese AAAA-MM."""
    from app.reptech.registry import active_model
    from app.reptech.topic_model import active_run, general_topics
    f = ra.ReptechFilters(period=month)
    f.validate()
    meta = ra.entity_meta(db, project_id)
    names = ra.topic_names(db, project_id)
    rows = ra.fetch_rows(db, project_id, f, meta)
    by: dict[str, list] = defaultdict(list)
    for r in rows:
        by[r.target_entity].append(r)
    keys = [SYSTEM_KEY] + sorted(set(meta) | {k for k in by if k})
    if kind == "social":
        inter = ra.fetch_interlocutions(db, project_id, {row_key(r) for r in rows})   # per coppia (D3)
        hist = ra.fetch_rows(db, project_id, ra.ReptechFilters(), meta)
        anomalies = ra.detect_social_anomalies(hist, meta, {month})
        replies = ra.entity_replies_to_private(db, project_id, rows, inter)
        out = [social_row(rows if k == SYSTEM_KEY else by.get(k, []), inter, k, meta, names, anomalies, replies)
               for k in keys]
        from app.reptech import params as rp
        cols = social_columns(rp.applied(db, project_id))
    elif kind == "news":
        general = general_topics(db, project_id)["news"]
        hist = ra.fetch_rows(db, project_id, ra.ReptechFilters(), meta)
        anomalies = ra.detect_anomalies([r for r in hist if r.source_type == "news"], meta, {month})
        out = [news_row(rows if k == SYSTEM_KEY else by.get(k, []), k, meta, names, general, anomalies) for k in keys]
        cols = NEWS_COLUMNS
    else:
        raise ValueError(f"kind deve essere uno di {list(KINDS)}")
    model, run = active_model(db, project_id), active_run(db, project_id)
    info = {"flusso": "social media e interazioni digitali" if kind == "social" else "news database",
            "mese": month, "prodotto_il": datetime.now(timezone.utc).replace(tzinfo=None).isoformat(timespec="seconds"),
            "modello_sentiment": model.version if model else None,
            "modello_topic_generali": run.model_version if run else None,
            "enti": len(keys) - 1}
    if kind == "social":
        info.update(windows_info(db, project_id))      # le finestre non toccano il flusso news
        info["esito_positivo_senza_risposta"] = entity_outcome_info(db, project_id, inter.values())
    return cols, out, info


def entity_outcome_info(db: Session, project_id: int, ils) -> str:
    """Spiegazione, per il foglio «Informazioni», degli esiti positivi senza risposta dati da un post
    dell'ente (decisione Q17), con il numero di quelli del file (interlocuzioni del mese, tutti gli enti).
    Il file non ha righe per interlocuzione: la spiegazione per singola interlocuzione è nel lettore."""
    ils = list(ils)
    roles = ra.outcome_roles(db, project_id, ils)
    n = sum(ra.positive_without_response_by_entity(il, roles.get(il.outcome_mention_id)) for il in ils)
    return (f"{n} interlocuzioni del mese con esito positivo senza risposta dell'ente, dato da un post dell'ente "
            "collegato all'interlocuzione che dichiara la risoluzione: nel lettore dei contenuti «Esito positivo "
            "senza risposta: risoluzione dichiarata dall'ente il <data>, oltre la finestra di risposta» (o «in un "
            "post collegato all'interlocuzione ma non abbinato come risposta», se pubblicato entro la finestra). "
            "Sono comprese in esito_positivo, non in esito_positivo_con_risposta")


def to_csv(cols, rows) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow([c for c, _ in cols])
    for r in rows:
        w.writerow(["" if r.get(c) is None else r.get(c) for c, _ in cols])
    return ("﻿" + buf.getvalue()).encode("utf-8")          # BOM: Excel apre l'UTF-8 correttamente


def to_xlsx(cols, rows, info) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook()
    ws = wb.active
    ws.title = "Indicatori"
    ws.append([c for c, _ in cols])
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for r in rows:
        ws.append([r.get(c) for c, _ in cols])
    ws.freeze_panes = "C2"
    leg = wb.create_sheet("Legenda")
    leg.append(["colonna", "descrizione"])
    for c, d in cols:
        leg.append([c, d])
    inf = wb.create_sheet("Informazioni")
    for k, v in info.items():
        inf.append([k, v])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()

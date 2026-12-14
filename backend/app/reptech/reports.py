"""Reportistica RepTech (RF-WEB-DASH-GEN-OBB-004).

Quattro report, tutti con i filtri della dashboard e gli stessi calcoli delle sezioni a schermo:
- `ente`: report annuale per singolo ente vigilato (social, news, dati della Banca, conflittualità);
- `tematico`: report sui principali fenomeni (ambiti di tutela del Dizionario Tematico e topic
  generali) oppure su un singolo ambito;
- `periodico`: andamento degli indicatori nel periodo (mese per mese e per ente, con anomalie);
- `classifica`: elenco degli enti ordinato per volume di interlocuzioni e per articoli negativi.

Ogni report è una struttura neutra (`Report` → sezioni con indicatori chiave, tabelle, note) resa
in XLSX, PDF o CSV a scelta. Il PDF segue un modello configurabile (`REPTECH_REPORT_TEMPLATE`:
file JSON con intestazione, piè di pagina, classificazione, colore, logo) da concordare con la Banca.
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.reptech import analytics as ra
from app.reptech.core.labels import SENTIMENT_CLASSES, score_to_class
from app.reptech.pairs import distinct_contents, row_key

KINDS = ("ente", "tematico", "periodico", "classifica")
FORMATS = ("pdf", "xlsx", "csv")
KIND_TITLES = {"ente": "Report annuale per ente vigilato", "tematico": "Report tematico",
               "periodico": "Report periodico sull'andamento degli indicatori",
               "classifica": "Enti vigilati per interlocuzioni e articoli negativi"}
TOP_CONTENTS = 10
SNIPPET = 220


class ReportError(ValueError):
    pass


@dataclass
class Section:
    title: str
    kv: list[tuple[str, Any]] | None = None               # indicatori chiave (etichetta, valore)
    columns: list[str] | None = None                       # tabella
    rows: list[list[Any]] | None = None
    notes: list[str] = field(default_factory=list)


@dataclass
class Report:
    kind: str
    title: str
    subtitle: str
    info: list[tuple[str, Any]]
    sections: list[Section]

    @property
    def slug(self) -> str:
        return re.sub(r"[^a-z0-9]+", "-", f"{self.kind} {self.subtitle}".lower()).strip("-")[:60]


# --- helper di calcolo ----------------------------------------------------------------------

def _judgement(score: float | None) -> str | None:
    return score_to_class(max(-1.0, min(1.0, score))) if score is not None else None


def _minutes(v: float | None) -> int | None:
    return round(v) if v is not None else None


def _is_user(r) -> bool:
    return r.source_type == "post" and r.author_role == "utente"


def _is_news(r) -> bool:
    return r.source_type == "news"


def _neg(r) -> bool:
    return ra._is_neg(r)


def _monthly(rows, inter) -> tuple[list[str], list[list]]:
    """Andamento mese per mese. `rows` ha una riga per valutazione, `inter` è per chiave di riga
    (`pairs.row_key`). Post e articoli (anche quelli su tutela) si contano per contenuto; giudizi,
    score e interlocuzioni (con risposte ed esiti) per valutazione (D8)."""
    by: dict[str, list] = defaultdict(list)
    for r in rows:
        m = ra._month(r.published_at)
        if m:
            by[m].append(r)
    cols = ["Mese", "Post utenti", "% post negativi", "Score medio post", "Interlocuzioni",
            "Con risposta", "% esito positivo", "Articoli", "Articoli su tutela", "% articoli negativi",
            "Score medio articoli"]
    out = []
    for m in sorted(by):
        v = by[m]
        user, arts = [r for r in v if _is_user(r)], [r for r in v if _is_news(r)]
        ils = [inter[row_key(r)] for r in user if r.is_interlocution and row_key(r) in inter]
        o = ra.outcome_stats(ils)
        out.append([m, len(distinct_contents(user)), ra._pct(sum(map(_neg, user)), len(user)),
                    ra._avg(r.sentiment_score for r in user),
                    sum(bool(r.is_interlocution) for r in user), o["answered"], o["resolved_pct"],
                    len(distinct_contents(arts)), len(distinct_contents(r for r in arts if r.topic_primary)),
                    ra._pct(sum(map(_neg, arts)), len(arts)), ra._avg(r.sentiment_score for r in arts)])
    return cols, out


def _sentiment_table(rows) -> Section:
    user = ra._sentiment_split([r for r in rows if _is_user(r)])
    arts = ra._sentiment_split([r for r in rows if _is_news(r)])
    return Section("Distribuzione del sentiment", columns=["Giudizio", "Post utenti", "Articoli"],
                   rows=[[c, user[c], arts[c]] for c in SENTIMENT_CLASSES])


def _topic_rows(rows, names, meta, top_entities: int = 3) -> list[list]:
    """Per ambito (quello della valutazione): post e articoli per contenuto, interlocuzioni, giudizi,
    score ed enti per valutazione (D8), come `analytics.topic_detail`."""
    by: dict[str, list] = defaultdict(list)
    for r in rows:
        if _is_user(r) or _is_news(r):
            by[r.topic_primary or "__none__"].append(r)
    out = []
    for t, v in sorted(by.items(), key=lambda x: (x[0] == "__none__", -len(x[1]), x[0])):
        ents = Counter(r.target_entity for r in v if r.target_entity).most_common(top_entities)
        out.append([names.get(t, "Nessun ambito" if t == "__none__" else t),
                    len(distinct_contents(r for r in v if _is_user(r))),
                    sum(bool(r.is_interlocution) for r in v if _is_user(r)),
                    len(distinct_contents(r for r in v if _is_news(r))),
                    ra._pct(sum(map(_neg, v)), len(v)), ra._avg(r.sentiment_score for r in v),
                    ", ".join(meta.get(k, {}).get("name", k) for k, _ in ents)])
    return out


_TOPIC_COLS = ["Ambito", "Post utenti", "Interlocuzioni", "Articoli", "% negativi", "Score medio", "Enti più coinvolti"]


def _most_negative(db: Session, rows, meta, names, n: int = TOP_CONTENTS) -> Section:
    """Valutazioni più negative, con l'ente della valutazione: un contenuto negativo verso due enti
    compare una volta per ente."""
    from app.models import Mention
    cand = sorted((r for r in rows if (_is_user(r) or _is_news(r)) and r.sentiment_score is not None and r.sentiment_score < 0),
                  key=lambda r: (r.sentiment_score, -(r.likes or 0), r.id, r.target_entity or ""))[:n]
    texts = {m.id: m for m in db.query(Mention.id, Mention.title, Mention.text, Mention.url)
             .filter(Mention.id.in_([r.id for r in cand]))} if cand else {}
    out = []
    for r in cand:
        m = texts.get(r.id)
        body = " ".join(x for x in ((m.title if m else None), (m.text if m else None)) if x) if m else ""
        body = re.sub(r"\s+", " ", body).strip()
        out.append([r.published_at.strftime("%Y-%m-%d") if r.published_at else None,
                    "articolo" if _is_news(r) else "post", r.channel,
                    meta.get(r.target_entity, {}).get("name", r.target_entity),
                    names.get(r.topic_primary, r.topic_primary) if r.topic_primary else None,
                    r.sentiment_score, body[:SNIPPET] + ("…" if len(body) > SNIPPET else ""),
                    m.url if m else None])
    return Section("Contenuti più negativi", columns=["Data", "Fonte", "Canale", "Ente", "Ambito", "Score", "Testo", "Link"],
                   rows=out, notes=[] if out else ["Nessun contenuto classificato nel perimetro."])


def _social_kv(s: dict) -> list[tuple[str, Any]]:
    p, i, e = s["posts"], s["interlocutions"], s["entity_posts"]
    return [("Post degli utenti", p["total"]), ("di cui menzioni esplicite", p["explicit"]),
            ("di cui menzioni implicite", p["implicit"]),
            ("Utenti distinti", p["authors"]["users"]), ("Utenti con più di un post", p["authors"]["multi_post_users"]),
            ("Post pubblicati dall'ente", e["total"]), ("di cui repost esclusi", e["no_repost"]),
            ("di cui inviati a utenti specifici", e["to_users"]),
            ("Risposte dell'ente a post di utenti privati", e["replies_to_private"]),
            ("Post dell'ente che citano un utente (@)", e["citing_users"]),
            ("Score medio dei post", p["avg_score"]), ("Giudizio medio dei post", _judgement(p["avg_score"])),
            ("Interlocuzioni", i["total"]), ("Reiterazioni", i["reiterations"]),
            ("di cui sullo stesso argomento", i["reiterations_same_topic"]),
            ("Esplicite con risposta dell'ente (%)", i["explicit_answered_pct"]),
            ("Interlocuzioni con risposta dell'ente, su tutte le interlocuzioni (%)", i["answered_pct"]),
            ("Tempo medio di prima risposta, sulle esplicite (min)", _minutes(i["avg_first_response_minutes"])),
            ("Tempo medio di prima risposta, su tutte le interlocuzioni (min)",
             _minutes(i["avg_first_response_minutes_all"])),
            ("Interlocuzioni con risposta", i["answered"]),
            ("Interlocuzioni con esito positivo, su tutte le interlocuzioni", i["resolved_all"]),
            ("di cui con risposta dell'ente", i["resolved"]),
            ("di cui dopo che l'utente ha dovuto riscrivere (reiterazione prima dell'esito o sullo stesso argomento)",
             i["resolved_after_reiteration"]),
            ("Esito positivo sulle interlocuzioni con risposta (%)", i["resolved_pct"]),
            ("Interlocuzioni passate in privato (DM, e-mail, numero verde)", i["private_handoff"]),
            ("Tempo medio di risoluzione (min)", _minutes(i["avg_resolution_minutes"])),
            ("Tempo medio di intervento (min)", _minutes(i["avg_intervention_minutes"])),
            ("Tempo medio di risoluzione dichiarata dall'ente (min)", _minutes(i["avg_entity_resolution_minutes"])),
            ("Tempo medio di conferma dell'utente (min)", _minutes(i["avg_user_confirmation_minutes"]))]


def _tone_section(s: dict) -> Section:
    il = {t["tone"]: t for t in s["interlocutions"]["tones"]}
    rows = [[t["label"], t["count"], t["pct"], (il.get(t["tone"]) or {}).get("count", 0), t["avg_score"], t["negative_pct"]]
            for t in s["posts"]["tones"]]
    return Section("Tono dei post degli utenti", columns=["Tono", "Post", "Quota (%)", "di cui interlocuzioni",
                                                          "Score medio", "% negativi"], rows=rows,
                   notes=[f"Sentiment affinato dal tono (es. ironia) su {s['posts']['tone_refined']} post."]
                   if s["posts"]["tone_refined"] else [])


def _news_kv(d: dict) -> list[tuple[str, Any]]:
    t = d["totals"]
    return [("Articoli", t["articles"]), ("di cui su tematiche di tutela", t["tutela"]),
            ("Quota su tematiche di tutela (%)", t["tutela_pct"]), ("Score medio degli articoli", t["avg_score"]),
            ("Score medio degli articoli di tutela", t["avg_score_tutela"])]


def _filters_text(f: ra.ReptechFilters, meta, names) -> str:
    parts = []
    if f.period:
        parts.append(f"periodo {f.period}")
    if f.entities:
        parts.append("enti " + ", ".join(meta.get(k, {}).get("name", k) for k in f.entities))
    if f.categories:
        parts.append("categorie " + ", ".join(f.categories))
    if f.topics:
        parts.append("ambiti " + ", ".join(names.get(t, t) for t in f.topics))
    if f.sentiments:
        parts.append("sentiment " + ", ".join(f.sentiments))
    if f.channels:
        parts.append("canali " + ", ".join(f.channels))
    if f.langs:
        parts.append("lingue " + ", ".join("non determinata" if x == "und" else x for x in f.langs))
    if f.model is not None:
        parts.append(f"modello {f.model}")
    return "; ".join(parts) or "nessuno (tutti i contenuti)"


def _info(db: Session, project_id: int, f, meta, names, extra: list | None = None) -> list[tuple[str, Any]]:
    from app.reptech.registry import active_model
    from app.reptech.topic_model import active_run
    from app.reptech import params as rp
    model, run = active_model(db, project_id), active_run(db, project_id)
    w = rp.applied(db, project_id)         # valori dell'ultimo ricalcolo: quelli dei dati del report
    return [*(extra or []), ("Filtri", _filters_text(f, meta, names)),
            ("Finestre del motore (giorni)", f"risposta {w['response_window_days']}, reiterazione "
                                            f"{w['reiteration_window_days']}, esito {w['resolution_window_days']}"),
            ("Stato dei dati", rp.pending_text(db, project_id)),
            ("Prodotto il", datetime.now(timezone.utc).replace(tzinfo=None).isoformat(timespec="seconds") + " UTC"),
            ("Modello di sentiment", model.version if model else None),
            ("Modello dei topic generali", run.model_version if run else None)]


# --- i quattro report ------------------------------------------------------------------------

def _entity_report(db, pid, f, meta, names, entity: str | None, year: int | None) -> Report:
    from app.reptech.annual import annual, available_years
    if not entity:
        raise ReportError("Il report annuale richiede l'ente (parametro entity)")
    if entity not in meta:
        raise ReportError("Ente non presente nel Dizionario Enti")
    if year is None:
        years = available_years(db, pid, ra.filters_meta(db, pid, meta)["years"])
        year = years[-1] if years else datetime.now().year
    fy = ra.ReptechFilters(period=str(year), entities=(entity,), channels=f.channels, langs=f.langs, model=f.model)
    rows = ra.fetch_rows(db, pid, fy, meta)
    inter = ra.fetch_interlocutions(db, pid, {row_key(r) for r in rows})
    m = meta[entity]
    s = ra.social(rows, inter, replies_to_private=ra.entity_replies_to_private(db, pid, rows, inter))
    d = ra.news(rows, {})
    sections = [Section("Anagrafica", kv=[("Denominazione", m.get("name")), ("Codice ABI", m.get("abi")),
                                           ("Classificazione di vigilanza", m.get("category")), ("Anno", str(year))]),
                Section("Social media e interazioni digitali", kv=_social_kv(s)),
                Section("News", kv=_news_kv(d)),
                _sentiment_table(rows)]
    cols, mon = _monthly(rows, inter)
    sections.append(Section("Andamento mensile", columns=cols, rows=mon))
    sections.append(Section("Ambiti di tutela", columns=_TOPIC_COLS, rows=_topic_rows(rows, names, meta)))
    sections.append(_tone_section(s))
    # dati della Banca e posizionamento: confronto con tutti gli enti (non solo quello del report)
    ann = annual(db, pid, ra.ReptechFilters(channels=f.channels, langs=f.langs), year)
    hist = []
    for y in ann["years"]:
        blk = ann["by_year"][str(y)]
        e = next((x for x in blk["entities"] if x["entity"] == entity), None)
        if e:
            hist.append([str(y), e["posts"], e["interlocutions"], e["rapporti"], e["interlocutions_100k"], e["reclami"],
                         e["reclami_100k"], e["esposti"], e["ricorsi_abf"], e["octile"],
                         blk["medians"]["interlocutions"]["per_100k"]])
    sections.append(Section(
        "Dati della Banca e conflittualità (anno e due precedenti)",
        columns=["Anno", "Post", "Interlocuzioni", "Rapporti", "Interlocuzioni /100k", "Reclami", "Reclami /100k",
                 "Esposti", "Ricorsi ABF", "Ottile (1-8)", "Mediana enti interlocuzioni /100k"],
        rows=hist, notes=["Ottile di posizionamento sulle interlocuzioni ogni 100.000 rapporti rispetto agli altri "
                          "enti del dizionario: 1 = meno interlocuzioni, 8 = più interlocuzioni."]))
    sections.append(_most_negative(db, rows, meta, names))
    return Report("ente", KIND_TITLES["ente"], f"{m.get('name')} - {year}",
                  _info(db, pid, fy, meta, names, [("Ente", m.get("name")), ("Anno", str(year))]), sections)


def _thematic_report(db, pid, f, meta, names, topic: str | None) -> Report:
    from app.reptech.topic_model import general_topics
    rows = ra.fetch_rows(db, pid, f, meta)
    if topic:
        if topic not in names:
            raise ReportError("Ambito non presente nel Dizionario Tematico")
        t = ra.topic_detail(rows, topic, meta)
        sel = [r for r in rows if r.topic_primary == topic]
        inter = ra.fetch_interlocutions(db, pid, {row_key(r) for r in sel})
        cols, mon = _monthly(sel, inter)
        tot = t["totals"]
        sections = [
            Section("Sintesi", kv=[("Ambito", names[topic]), ("Post degli utenti", tot["posts"]),
                                   ("Interlocuzioni", tot["interlocutions"]), ("Articoli", tot["articles"]),
                                   ("Score medio", tot["avg_score"]), ("Giudizio medio", _judgement(tot["avg_score"]))]),
            Section("Concentrazione per ente", columns=["Ente", "Post", "Articoli", "Totale", "Quota (%)", "% negativi", "Score medio"],
                    rows=[[e["name"], e["posts"], e["articles"], e["count"], e["share_pct"], e["negative_pct"], e["avg_score"]]
                          for e in t["entities"]]),
            _sentiment_table(sel),
            Section("Andamento mensile", columns=cols, rows=mon),
            Section("Parole chiave che hanno determinato la classificazione", columns=["Parola chiave", "Contenuti"],
                    rows=[[k["keyword"], k["count"]] for k in t["keywords"]]),
            _most_negative(db, sel, meta, names)]
        return Report("tematico", KIND_TITLES["tematico"], names[topic],
                      _info(db, pid, f, meta, names, [("Ambito", names[topic])]), sections)
    series = [t for t, _ in Counter(r.topic_primary for r in rows if r.topic_primary).most_common(5)]
    by_m: dict[str, Counter] = defaultdict(Counter)
    for r in rows:
        mo = ra._month(r.published_at)
        if mo and r.topic_primary in series:
            by_m[mo][r.topic_primary] += 1
    sections = [Section("Principali fenomeni (ambiti di tutela)", columns=_TOPIC_COLS, rows=_topic_rows(rows, names, meta)),
                Section("Andamento mensile dei principali ambiti", columns=["Mese", *[names.get(t, t) for t in series]],
                        rows=[[mo, *[c.get(t, 0) for t in series]] for mo, c in sorted(by_m.items())])]
    gen = general_topics(db, pid)
    for scope, label, pick in (("news", "negli articoli", _is_news), ("post", "nei post degli utenti", _is_user)):
        sub = [r for r in rows if pick(r)]
        br = ra._general_breakdown(distinct_contents(sub), gen[scope])    # topic generali per contenuto (D10)
        if br:
            sections.append(Section(f"Topic generali {label} (non supervisionati)",
                                    columns=["Topic", "Parole rappresentative", "Contenuti", "Quota (%)", "Score medio"],
                                    rows=[[g["label"], ", ".join(g["keywords"][:8]), g["count"], g.get("pct"), g["avg_score"]]
                                          for g in br]))
    return Report("tematico", KIND_TITLES["tematico"], "Principali fenomeni", _info(db, pid, f, meta, names), sections)


def _periodic_report(db, pid, f, meta, names) -> Report:
    from app.reptech.topic_model import general_topics
    rows = ra.fetch_rows(db, pid, f, meta)
    inter = ra.fetch_interlocutions(db, pid, {row_key(r) for r in rows})
    s = ra.social(rows, inter, replies_to_private=ra.entity_replies_to_private(db, pid, rows, inter))
    d = ra.news(rows, general_topics(db, pid)["news"])
    cols, mon = _monthly(rows, inter)
    ents = ra.entities_table(rows, inter, meta)
    neg_art = Counter(r.target_entity for r in rows if _is_news(r) and _neg(r))
    hist = ra.fetch_rows(db, pid, ra.ReptechFilters(entities=f.entities, categories=f.categories,
                                                    channels=f.channels, langs=f.langs), meta)
    months = {r[0] for r in mon}
    anomalies = ra.detect_anomalies([r for r in hist if _is_news(r)], meta, months or None)
    social_anom = ra.detect_social_anomalies(hist, meta, months or None)
    sections = [Section("Social media e interazioni digitali", kv=_social_kv(s)), Section("News", kv=_news_kv(d)),
                Section("Andamento mensile degli indicatori", columns=cols, rows=mon), _tone_section(s),
                Section("Indicatori per ente", columns=["Ente", "Categoria", "Post", "Interlocuzioni", "% post negativi",
                                                        "Articoli", "Articoli negativi", "% esplicite con risposta",
                                                        "Prima risposta (min)", "% esito positivo", "Score medio post"],
                        rows=[[e["name"], e["category"], e["posts"], e["interlocutions"], e["negative_pct"], e["articles"],
                               neg_art.get(e["entity"], 0), e["response_rate"], _minutes(e["avg_first_response_minutes"]),
                               e["resolved_pct"], e["avg_score"]] for e in ents]),
                Section("Anomalie negli articoli", columns=["Mese", "Ente", "Tipo", "Valore", "Norma", "Intensità"],
                        rows=[[a["month"], a["name"], "crescita articoli" if a["kind"] == "volume" else "virata negativa",
                               a["value"], a["baseline"], a["severity"]] for a in anomalies],
                        notes=[] if anomalies else ["Nessuna anomalia nel periodo."]),
                Section("Anomalie sui social", columns=["Mese", "Ente", "Indicatore", "Valore", "Norma", "Intensità"],
                        rows=[[a["month"], a["name"], {"interlocutions": "interlocuzioni", "reposts": "repost",
                                                       "likes": "like"}[a["kind"]],
                               a["value"], a["baseline"], a["severity"]] for a in social_anom],
                        notes=[] if social_anom else ["Nessuna anomalia nel periodo."])]
    return Report("periodico", KIND_TITLES["periodico"], f.period or "Intero periodo disponibile",
                  _info(db, pid, f, meta, names), sections)


def ranking_rows(rows, meta) -> list[dict]:
    """Per ente: interlocuzioni (e negative) e articoli (e negativi). Pura, testata."""
    by: dict[str, list] = defaultdict(list)
    for r in rows:
        by[r.target_entity].append(r)
    out = []
    for k in sorted(set(by) | set(meta)):
        if not k:
            continue
        v = by.get(k, [])
        ils = [r for r in v if _is_user(r) and r.is_interlocution]
        arts = [r for r in v if _is_news(r)]
        out.append({"entity": k, "name": meta.get(k, {}).get("name", k), "category": meta.get(k, {}).get("category"),
                    "interlocutions": len(ils), "interlocutions_negative": sum(map(_neg, ils)),
                    "articles": len(arts), "articles_negative": sum(map(_neg, arts)),
                    "articles_negative_pct": ra._pct(sum(map(_neg, arts)), len(arts))})
    return out


def _ranking_report(db, pid, f, meta, names) -> Report:
    items = ranking_rows(ra.fetch_rows(db, pid, f, meta), meta)
    cols = ["Pos.", "Ente", "Categoria", "Interlocuzioni", "di cui negative", "Articoli negativi", "Articoli", "% articoli negativi"]

    def table(key):
        srt = sorted(items, key=lambda x: (-x[key], -x["interlocutions" if key != "interlocutions" else "articles_negative"], x["name"]))
        return [[i + 1, x["name"], x["category"], x["interlocutions"], x["interlocutions_negative"], x["articles_negative"],
                 x["articles"], x["articles_negative_pct"]] for i, x in enumerate(srt)]
    return Report("classifica", KIND_TITLES["classifica"], f.period or "Intero periodo disponibile",
                  _info(db, pid, f, meta, names),
                  [Section("Ordinati per volume di interlocuzioni", columns=cols, rows=table("interlocutions")),
                   Section("Ordinati per articoli con sentiment negativo", columns=cols, rows=table("articles_negative"))])


def build(db: Session, project_id: int, kind: str, f: ra.ReptechFilters, *, entity: str | None = None,
          year: int | None = None, topic: str | None = None) -> Report:
    if kind not in KINDS:
        raise ReportError(f"Tipo di report non valido: usare uno di {list(KINDS)}")
    meta, names = ra.entity_meta(db, project_id), ra.topic_names(db, project_id)
    if kind == "ente":
        return _entity_report(db, project_id, f, meta, names, entity, year)
    if kind == "tematico":
        return _thematic_report(db, project_id, f, meta, names, topic)
    if kind == "periodico":
        return _periodic_report(db, project_id, f, meta, names)
    return _ranking_report(db, project_id, f, meta, names)


# --- resa ------------------------------------------------------------------------------------

def _fmt(v: Any) -> str:
    if v is None:
        return "-"
    if isinstance(v, bool):
        return "sì" if v else "no"
    if isinstance(v, float):
        s = f"{v:,.2f}".rstrip("0").rstrip(".") if abs(v) < 1e6 else f"{v:,.0f}"
        return s.replace(",", "§").replace(".", ",").replace("§", ".")
    if isinstance(v, int):
        return f"{v:,}".replace(",", ".")
    return str(v)


def to_csv(rep: Report) -> bytes:
    """Un solo file: blocchi per sezione (riga titolo, intestazione, righe) separati da una riga vuota."""
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow([rep.title, rep.subtitle])
    for k, v in rep.info:
        w.writerow([k, "" if v is None else v])
    for s in rep.sections:
        w.writerow([])
        w.writerow([f"## {s.title}"])
        if s.kv:
            w.writerow(["indicatore", "valore"])
            for k, v in s.kv:
                w.writerow([k, "" if v is None else v])
        if s.columns:
            w.writerow(s.columns)
            for r in s.rows or []:
                w.writerow(["" if x is None else x for x in r])
        for n in s.notes:
            w.writerow([f"Nota: {n}"])
    return ("﻿" + buf.getvalue()).encode("utf-8")


def _sheet_name(title: str, used: set[str]) -> str:
    base = re.sub(r"[\[\]:*?/\\]", " ", title)[:28].strip() or "Sezione"
    name, i = base, 2
    while name.lower() in used:
        name, i = f"{base[:25]} {i}", i + 1
    used.add(name.lower())
    return name


def to_xlsx(rep: Report) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    wb = Workbook()
    ws = wb.active
    ws.title = "Report"
    ws.append([rep.title])
    ws["A1"].font = Font(bold=True, size=14)
    ws.append([rep.subtitle])
    ws.append([])
    for k, v in rep.info:
        ws.append([k, v])
    ws.append([])
    ws.append(["Sezioni"])
    ws.cell(ws.max_row, 1).font = Font(bold=True)
    used = {"report"}
    for s in rep.sections:
        name = _sheet_name(s.title, used)
        ws.append([name, s.title])
        sh = wb.create_sheet(name)
        sh.append([s.title])
        sh["A1"].font = Font(bold=True, size=12)
        if s.kv:
            for k, v in s.kv:
                sh.append([k, v])
        if s.columns:
            if s.kv:
                sh.append([])
            sh.append(s.columns)
            for c in sh[sh.max_row]:
                c.font = Font(bold=True)
                c.alignment = Alignment(wrap_text=True, vertical="top")
            for r in s.rows or []:
                sh.append(r)
        for n in s.notes:
            sh.append([f"Nota: {n}"])
        sh.column_dimensions["A"].width = 44 if s.kv else 18
        for col in "BCDEFGHIJKL":
            sh.column_dimensions[col].width = 16
    ws.column_dimensions["A"].width = 34
    ws.column_dimensions["B"].width = 70
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


DEFAULT_TEMPLATE = {"intestazione": "RepTech - monitoraggio della reputazione degli enti vigilati",
                    "piede": "Documento generato automaticamente dalla piattaforma RepTech",
                    "classificazione": "Uso interno", "colore": "#1F3A5F", "logo": None}


def load_template() -> dict:
    """Modello del PDF: default neutro, sovrascrivibile con il file JSON indicato da
    `REPTECH_REPORT_TEMPLATE` (il modello concordato con la Banca)."""
    from app.config import settings
    tpl = dict(DEFAULT_TEMPLATE)
    path = settings.reptech_report_template
    if path:
        with open(path, encoding="utf-8") as fh:
            tpl.update({k: v for k, v in json.load(fh).items() if k in DEFAULT_TEMPLATE})
    return tpl


def _pdf_text(v: Any) -> str:
    """Testo sicuro per i font standard del PDF (WinAnsi) e per il markup dei Paragraph."""
    s = _fmt(v).encode("cp1252", "replace").decode("cp1252")
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def to_pdf(rep: Report, template: dict | None = None) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    tpl = template or load_template()
    accent = colors.HexColor(tpl.get("colore") or DEFAULT_TEMPLATE["colore"])
    page = landscape(A4)
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Title"], textColor=accent, fontSize=18, alignment=0, spaceAfter=2)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], textColor=accent, fontSize=12, spaceBefore=10, spaceAfter=4)
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=8, leading=10)
    cell = ParagraphStyle("c", parent=body, fontSize=7, leading=8.5)
    head = ParagraphStyle("h", parent=cell, textColor=colors.white, fontName="Helvetica-Bold")
    small = ParagraphStyle("s", parent=body, fontSize=7, textColor=colors.grey)

    def frame(canvas, doc):
        canvas.saveState()
        w, h = page
        canvas.setFillColor(accent)
        canvas.rect(0, h - 12 * mm, w, 12 * mm, stroke=0, fill=1)
        canvas.setFillColor(colors.white)
        canvas.setFont("Helvetica-Bold", 9)
        canvas.drawString(12 * mm, h - 8 * mm, _pdf_text(tpl.get("intestazione")).replace("&amp;", "&"))
        canvas.drawRightString(w - 12 * mm, h - 8 * mm, _pdf_text(tpl.get("classificazione")).replace("&amp;", "&"))
        canvas.setFillColor(colors.grey)
        canvas.setFont("Helvetica", 7)
        canvas.drawString(12 * mm, 7 * mm, _pdf_text(f"{tpl.get('piede')} - {rep.title}: {rep.subtitle}").replace("&amp;", "&"))
        canvas.drawRightString(w - 12 * mm, 7 * mm, f"Pagina {doc.page}")
        canvas.restoreState()

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=page, leftMargin=12 * mm, rightMargin=12 * mm, topMargin=18 * mm,
                            bottomMargin=14 * mm, title=f"{rep.title} - {rep.subtitle}", author="RepTech")
    width = page[0] - 24 * mm
    story: list = []
    if tpl.get("logo") and os.path.isfile(tpl["logo"]):       # logo mancante: il report esce comunque
        story.append(Image(tpl["logo"], width=40 * mm, height=14 * mm, kind="proportional"))
    story += [Paragraph(_pdf_text(rep.title), h1), Paragraph(_pdf_text(rep.subtitle), h2)]
    info = Table([[Paragraph(_pdf_text(k), body), Paragraph(_pdf_text(v), body)] for k, v in rep.info],
                 colWidths=[50 * mm, width - 50 * mm])
    info.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("TEXTCOLOR", (0, 0), (0, -1), colors.grey)]))
    story.append(info)
    zebra = colors.HexColor("#F3F4F6")
    for s in rep.sections:
        story.append(Paragraph(_pdf_text(s.title), h2))
        if s.kv:
            t = Table([[Paragraph(_pdf_text(k), body), Paragraph(_pdf_text(v), body)] for k, v in s.kv],
                      colWidths=[95 * mm, 60 * mm], hAlign="LEFT")
            t.setStyle(TableStyle([("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.white, zebra]),
                                   ("VALIGN", (0, 0), (-1, -1), "TOP")]))
            story.append(t)
        if s.columns:
            ncol = len(s.columns)
            # colonna di testo lungo (es. "Testo") più larga
            weights = [4 if c in ("Testo", "Parole rappresentative") else 2 if c in ("Ente", "Ambito", "Topic", "Enti più coinvolti", "Link") else 1
                       for c in s.columns]
            cw = [width * w / sum(weights) for w in weights]
            data = [[Paragraph(_pdf_text(c), head) for c in s.columns]]
            data += [[Paragraph(_pdf_text(x), cell) for x in r] for r in (s.rows or [])]
            t = Table(data, colWidths=cw, repeatRows=1)
            t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), accent),
                                   ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, zebra]),
                                   ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                   ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#E5E7EB"))]))
            if ncol and (s.rows or []):
                story.append(t)
            elif ncol:
                story.append(Paragraph("Nessun dato nel perimetro selezionato.", small))
        for n in s.notes:
            story.append(Paragraph(_pdf_text(n), small))
        story.append(Spacer(1, 3 * mm))
    doc.build(story, onFirstPage=frame, onLaterPages=frame)
    return buf.getvalue()


def render(rep: Report, fmt: str) -> tuple[bytes, str]:
    if fmt == "pdf":
        return to_pdf(rep), "application/pdf"
    if fmt == "xlsx":
        return to_xlsx(rep), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    if fmt == "csv":
        return to_csv(rep), "text/csv; charset=utf-8"
    raise ReportError(f"Formato non valido: usare uno di {list(FORMATS)}")


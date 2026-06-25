from __future__ import annotations

import io

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Inches, Pt

from app.metrics.aggregate import daily_visibility_components, summarize
from app.metrics.indices import reputational_impact_index, visibility_index
from app.metrics.insights import enriched_top_authors, weekly_volume
from app.metrics.themes import theme_breakdown

_ACCENT = RGBColor(0x7C, 0x3A, 0xED)


def _it(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def _blank(prs):
    return prs.slides.add_slide(prs.slide_layouts[6])  # layout vuoto


def _title(slide, text, top=0.4):
    box = slide.shapes.add_textbox(Inches(0.5), Inches(top), Inches(12.3), Inches(0.9))
    p = box.text_frame.paragraphs[0]
    p.text = text
    p.font.size = Pt(28)
    p.font.bold = True
    p.font.color.rgb = _ACCENT


def _bullets(slide, lines, top=1.5, size=18):
    tf = slide.shapes.add_textbox(Inches(0.7), Inches(top), Inches(12), Inches(5.5)).text_frame
    tf.word_wrap = True
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = line
        p.font.size = Pt(size)


def _table(slide, headers, body, top=1.5):
    rows = len(body) + 1
    cols = len(headers)
    tbl = slide.shapes.add_table(rows, cols, Inches(0.7), Inches(top), Inches(12), Inches(0.4 * rows)).table
    for c, h in enumerate(headers):
        tbl.cell(0, c).text = h
    for r, line in enumerate(body, start=1):
        for c, val in enumerate(line):
            tbl.cell(r, c).text = val


def _bar(slide, categories, values, chart_type):
    # Fallback atomico: categorie e valori vanno sempre tenuti allineati
    # (lunghezze uguali), così un eventuale chiamante con liste vuote non
    # produce un grafico malformato.
    if not categories:
        categories, values = ["—"], [0]
    cd = CategoryChartData()
    cd.categories = categories
    cd.add_series("Serie", tuple(values))
    slide.shapes.add_chart(chart_type, Inches(0.7), Inches(1.5), Inches(12), Inches(5.3), cd)


def build_deck(rows, config, project_name, period, insight=None, taxonomy=None):
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    # 1. Title
    s = _blank(prs)
    _title(s, project_name, top=2.6)
    sub = ["Report di analisi"]
    if period.get("from") or period.get("to"):
        sub.append(f"Periodo: {period.get('from') or '…'} – {period.get('to') or '…'}")
    if period.get("channel"):
        sub.append(f"Canale: {period['channel']}")
    _bullets(s, sub, top=3.6)

    if not rows:
        s = _blank(prs)
        _title(s, "Nessun dato")
        _bullets(s, ["Nessun dato per i filtri selezionati."])
        out = io.BytesIO(); prs.save(out); return out.getvalue()

    summary = summarize(rows)
    sb = summary["sentiment_breakdown"]

    # 2. Panoramica
    s = _blank(prs); _title(s, "Panoramica")
    _bullets(s, [
        f"Mentions: {_it(summary['total_mentions'])}",
        f"Reach totale: {_it(summary['total_reach'])}",
        f"Interazioni: {_it(summary['total_interactions'])}",
        f"Sentiment — Positivo: {sb['positive']} · Neutro: {sb['neutral']} · Negativo: {sb['negative']}",
    ])

    # 3. Sentiment (torta)
    s = _blank(prs); _title(s, "Sentiment")
    cd = CategoryChartData()
    cd.categories = ["Positivo", "Neutro", "Negativo"]
    cd.add_series("Sentiment", (sb["positive"], sb["neutral"], sb["negative"]))
    s.shapes.add_chart(XL_CHART_TYPE.PIE, Inches(2.5), Inches(1.5), Inches(8), Inches(5), cd)

    # 4. Volume nel tempo (barre)
    wv = weekly_volume(rows)
    s = _blank(prs); _title(s, "Volume nel tempo")
    _bar(s, [w["week_start"] for w in wv], [w["volume"] for w in wv], XL_CHART_TYPE.COLUMN_CLUSTERED)

    # 5. Canali (barre)
    ch = summary["channel_breakdown"][:10]
    s = _blank(prs); _title(s, "Mention per canale")
    _bar(s, [str(c["channel"] or "(n/d)") for c in ch], [c["volume"] for c in ch], XL_CHART_TYPE.BAR_CLUSTERED)

    # 6. Indici
    vis = visibility_index(daily_visibility_components(rows), config["visibility_weights"])
    rep = reputational_impact_index(rows, config)
    s = _blank(prs); _title(s, "Indici")
    _bullets(s, [
        f"Indice di Visibilità: {vis['value']:.1f} / 100",
        f"Impatto Reputazionale: {rep['value']:.1f}",
        f"Copertura sentiment: {rep['coverage'] * 100:.0f}%",
    ])

    # 7. Temi (condizionale)
    if taxonomy:
        themes = theme_breakdown(rows, None, taxonomy, config)["themes"][:8]
        s = _blank(prs); _title(s, "Temi principali")
        _table(s, ["Tema", "Volume", "Share", "Sentiment"], [
            [t["name"], str(t["volume"]), f"{t['share'] * 100:.0f}%",
             f"{t['sentiment_score']:.2f}" if t["sentiment_score"] is not None else "—"]
            for t in themes
        ])

    # 8. Top autori
    authors = enriched_top_authors(rows)[:10]
    s = _blank(prs); _title(s, "Top autori")
    _table(s, ["Autore", "Mentions", "Pos/Neg", "Interaz. medie"], [
        [str(a["author_handle"]), str(a["mentions"]), f"{a['pos']}/{a['neg']}", str(a["interactions_avg"])]
        for a in authors
    ])

    # 9. Insight AI (condizionale)
    if insight:
        s = _blank(prs); _title(s, "Insight AI")
        lines = []
        if insight.get("summary"):
            lines.append(insight["summary"])
        for t in insight.get("themes", [])[:4]:
            lines.append(f"• {t.get('title', '')}: {t.get('detail', '')}")
        for r in insight.get("recommendations", [])[:4]:
            lines.append(f"→ {r.get('title', '')}: {r.get('detail', '')}")
        _bullets(s, lines or ["(nessun contenuto)"], size=14)

    out = io.BytesIO(); prs.save(out); return out.getvalue()

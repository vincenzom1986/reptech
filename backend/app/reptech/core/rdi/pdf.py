"""Documentazione metodologica in PDF, dallo stesso Markdown di `methodology.render`.

Il portale chiede la firma digitale sui documenti che la prevedono: un PDF si firma sia in
PAdES sia in CAdES (.p7m), un Markdown no. Il convertitore copre SOLO il sottoinsieme che il
generatore usa (titoli #/##, paragrafi, elenchi «- », tabelle con «|», citazioni «>», blocchi
```…```, **grassetto**, `codice`, _corsivo_): niente dipendenze nuove oltre a reportlab, già usato
dai report. Font standard (cp1252): i pochi simboli fuori set si traslitterano invece di sparire.
"""
from __future__ import annotations

import io
import re
from xml.sax.saxutils import escape

_TRANSLIT = {"→": "->", "←": "<-", "≈": "~", "≥": ">=", "≤": "<=", "≠": "!=", "×": "x", "✓": "OK",
             "✗": "NO", "−": "-", "…": "...", " ": " "}


def _plain(s: str) -> str:
    for k, v in _TRANSLIT.items():
        s = s.replace(k, v)
    return s.encode("cp1252", "replace").decode("cp1252")


def _inline(s: str) -> str:
    """Markup in linea → mini-HTML di reportlab, con il testo sempre escapato."""
    s = _plain(s)
    codes: list[str] = []

    def keep(m: re.Match) -> str:
        codes.append(f'<font name="Courier">{escape(m.group(1))}</font>')
        return f"\x00{len(codes) - 1}\x00"

    s = re.sub(r"`([^`]+)`", keep, s)                    # prima il codice: dentro non si interpreta nulla
    s = escape(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"(?<![\w])_([^_]+?)_(?![\w])", r"<i>\1</i>", s)
    return re.sub(r"\x00(\d+)\x00", lambda m: codes[int(m.group(1))], s)


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _blocks(md: str) -> list[tuple[str, object]]:
    lines = md.splitlines()
    out: list[tuple[str, object]] = []
    i = 0
    while i < len(lines):
        ln = lines[i]
        st = ln.strip()
        if not st:
            i += 1
        elif st.startswith("```"):
            j = i + 1
            while j < len(lines) and not lines[j].strip().startswith("```"):
                j += 1
            out.append(("code", "\n".join(lines[i + 1:j])))
            i = j + 1
        elif st.startswith("### "):
            out.append(("h3", st[4:])); i += 1
        elif st.startswith("## "):
            out.append(("h2", st[3:])); i += 1
        elif st.startswith("# "):
            out.append(("h1", st[2:])); i += 1
        elif st.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                if not re.fullmatch(r"\|?[\s:|-]+\|?", lines[i].strip()):   # riga separatrice
                    rows.append(_cells(lines[i]))
                i += 1
            out.append(("table", rows))
        elif st.startswith("- "):
            items = []
            while i < len(lines) and lines[i].strip().startswith("- "):
                items.append(lines[i].strip()[2:]); i += 1
            out.append(("ul", items))
        elif st.startswith(">"):
            q = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                q.append(lines[i].strip().lstrip(">").strip()); i += 1
            out.append(("quote", " ".join(q)))
        else:
            p = [st]                               # la prima riga sempre (anche «#…» non titolo): niente cicli a vuoto
            i += 1
            while i < len(lines) and lines[i].strip() and not re.match(r"\s*(#|\||- |>|```)", lines[i]):
                p.append(lines[i].strip()); i += 1
            out.append(("p", " ".join(p)))
    return out


def _col_widths(rows: list[list[str]], n: int, width: float) -> list[float]:
    """Larghezze proporzionali al contenuto (la parola più lunga non va spezzata se c'è spazio):
    peso = max(parola più lunga del corpo, intestazione fino a 12, ~1/3 del testo più lungo) tra 7 e 30.
    Il minimo tiene interi i numeri («10.00»); le intestazioni lunghe (nomi di metriche) vanno a capo
    invece di rubare spazio; il tetto fa spezzare una parola enorme invece di schiacciare le altre
    colonne (una riga più alta di una pagina = LayoutError)."""
    w = []
    for j in range(n):
        head = rows[0][j] if j < len(rows[0]) else ""
        vals = [r[j] if j < len(r) else "" for r in rows[1:]]
        longest_word = max((len(x) for v in vals for x in v.split()), default=1)
        longest = max((len(v) for v in vals), default=1)
        w.append(min(30, max(7, longest_word + 1, min(len(head), 12), min(longest, 60) / 3)))
    tot = sum(w)
    return [width * x / tot for x in w]


def markdown_to_pdf(md: str, title: str = "Documentazione metodologica") -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import (ListFlowable, ListItem, Paragraph, Preformatted, SimpleDocTemplate,
                                    Spacer, Table, TableStyle)

    ss = getSampleStyleSheet()
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=9.5, leading=12.5, splitLongWords=True)
    cell = ParagraphStyle("c", parent=body, fontSize=7.5, leading=9.5)
    head = ParagraphStyle("hc", parent=cell, fontName="Helvetica-Bold")
    quote = ParagraphStyle("q", parent=body, leftIndent=8 * mm, textColor=colors.HexColor("#7a2e00"))
    code = ParagraphStyle("k", parent=ss["Code"], fontSize=7, leading=8.5, leftIndent=0, firstLineIndent=0,
                          backColor=colors.HexColor("#f3f3f3"), borderPadding=3)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=16 * mm,
                            bottomMargin=16 * mm, title=_plain(title), author="RepTech")
    width = doc.width
    flow: list = []
    for kind, val in _blocks(md):
        if kind == "h1":
            flow += [Paragraph(_inline(val), ss["Title"]), Spacer(1, 2 * mm)]
        elif kind == "h2":
            flow += [Spacer(1, 2 * mm), Paragraph(_inline(val), ss["Heading2"])]
        elif kind == "h3":
            flow += [Spacer(1, 1.5 * mm), Paragraph(_inline(val), ss["Heading3"])]
        elif kind == "p":
            flow += [Paragraph(_inline(val), body), Spacer(1, 1.5 * mm)]
        elif kind == "quote":
            flow += [Paragraph(_inline(val), quote), Spacer(1, 1.5 * mm)]
        elif kind == "ul":
            flow.append(ListFlowable([ListItem(Paragraph(_inline(x), body), leftIndent=10) for x in val],
                                     bulletType="bullet", start="•", leftIndent=10))
            flow.append(Spacer(1, 1.5 * mm))
        elif kind == "code":
            # Preformatted non va a capo: si spezzano a mano le righe lunghe (registro, comandi).
            per_line = int(width / (0.6 * 7)) - 2           # Courier: 0,6 em per carattere
            wrapped = []
            for ln in _plain(val).splitlines() or [""]:
                wrapped += [ln[k:k + per_line] for k in range(0, max(len(ln), 1), per_line)]
            flow += [Preformatted("\n".join(wrapped), code), Spacer(1, 2 * mm)]
        elif kind == "table" and val:
            n = max(len(r) for r in val)
            rows = [[Paragraph(_inline(c), head if r == 0 else cell) for c in row + [""] * (n - len(row))]
                    for r, row in enumerate(val)]
            t = Table(rows, colWidths=_col_widths(val, n, width), repeatRows=1)
            t.setStyle(TableStyle([
                ("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8e8e8")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]))
            flow += [t, Spacer(1, 2 * mm)]

    def footer(canvas, d):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.drawRightString(A4[0] - 16 * mm, 9 * mm, f"{_plain(title)} — pagina {d.page}")
        canvas.restoreState()

    doc.build(flow, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()

"""Documentazione metodologica in PDF, dallo stesso Markdown di `methodology.render`.

Il portale chiede la firma digitale sui documenti che la prevedono: un PDF si firma sia in
PAdES sia in CAdES (.p7m), un Markdown no. Il convertitore copre SOLO il sottoinsieme che il
generatore usa (titoli #/##, paragrafi, elenchi «- », tabelle con «|», citazioni «>», blocchi
```…```, **grassetto**, `codice`, _corsivo_): niente dipendenze nuove oltre a reportlab, già usato
dai report. Aspetto EY: logo, titoli leggeri, tabelle a sole righe orizzontali. Il font è EYInterstate se
i suoi file (con licenza, quindi non nel repository) sono in `assets/fonts` o nella cartella indicata da
`RDI_FONT_DIR`; altrimenti Helvetica. I pochi simboli fuori da cp1252 si traslitterano invece di sparire.
"""
from __future__ import annotations

import io
import os
import re
from pathlib import Path
from xml.sax.saxutils import escape

_TRANSLIT = {"→": "->", "←": "<-", "≈": "~", "≥": ">=", "≤": "<=", "≠": "!=", "×": "x", "✓": "OK",
             "✗": "NO", "−": "-", "…": "...", " ": " "}


ASSETS = Path(__file__).parent / "assets"
INK, GREY, LINE, YELLOW = "#2E2E38", "#747480", "#C4C4CD", "#FFE600"
_FACES = {"light": ("EYInterstate-Light", "EYInterstateLight"), "regular": ("EYInterstate-Regular", "EYInterstate"),
          "bold": ("EYInterstate-Bold", "EYInterstateBold"), "italic": ("EYInterstate-LightItalic", "EYInterstate-Italic")}


def _fonts() -> dict[str, str]:
    """Nomi dei font da usare: EYInterstate solo se ci sono almeno Light e Bold leggibili, se no Helvetica."""
    std = {"light": "Helvetica", "regular": "Helvetica", "bold": "Helvetica-Bold", "italic": "Helvetica-Oblique"}
    folder = Path(os.environ.get("RDI_FONT_DIR") or ASSETS / "fonts")
    found = {face: p for face, names in _FACES.items() for n in names for p in (folder / f"{n}.ttf",) if p.is_file()}
    if not {"light", "bold"} <= found.keys():
        return std
    try:
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        for face, path in found.items():
            pdfmetrics.registerFont(TTFont(f"EY-{face}", str(path)))
        got = {face: f"EY-{face if face in found else 'light'}" for face in std}
        pdfmetrics.registerFontFamily(got["light"], normal=got["light"], bold=got["bold"], italic=got["italic"],
                                      boldItalic=got["bold"])
        return got
    except Exception:                                  # noqa: BLE001 — un font illeggibile non deve fermare il PDF
        return std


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
        w.append(min(30, max(7, longest_word + 1, min(max(map(len, head.split()), default=1) + 2, 14), min(longest, 60) / 3)))
    tot = sum(w)
    return [width * x / tot for x in w]


def markdown_to_pdf(md: str, title: str = "Documentazione metodologica") -> bytes:
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (CondPageBreak, HRFlowable, ListFlowable, ListItem, Paragraph, Preformatted,
                                    SimpleDocTemplate, Spacer, Table, TableStyle)

    f, ink, side = _fonts(), HexColor(INK), 20 * mm
    pad = 6                                            # margine interno fisso delle pagine di reportlab
    body = ParagraphStyle("b", fontName=f["light"], fontSize=9.5, leading=14, textColor=ink, splitLongWords=True)
    h1 = ParagraphStyle("h1", parent=body, fontSize=25, leading=31)
    h2 = ParagraphStyle("h2", parent=body, fontSize=17, leading=22, spaceBefore=9 * mm, spaceAfter=3 * mm, keepWithNext=True)
    h3 = ParagraphStyle("h3", parent=body, fontName=f["bold"], fontSize=10.5, leading=14, spaceBefore=4 * mm,
                        spaceAfter=1.5 * mm, keepWithNext=True)
    quote = ParagraphStyle("q", parent=body, leftIndent=4 * mm, borderColor=HexColor(YELLOW))
    code = ParagraphStyle("k", fontName="Courier", fontSize=7, leading=9, textColor=ink)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=side - pad, rightMargin=side - pad, topMargin=30 * mm,
                            bottomMargin=20 * mm, title=_plain(title), author="EY")
    width = doc.width - 2 * pad
    flow: list = []
    for kind, val in _blocks(md):
        if kind == "h1":
            flow += [Spacer(1, 12 * mm), Paragraph(_inline(val), h1), Spacer(1, 5 * mm),
                     HRFlowable(width=24 * mm, thickness=2.5, color=HexColor(YELLOW), hAlign="LEFT"), Spacer(1, 6 * mm)]
        elif kind == "h2":
            flow += [CondPageBreak(45 * mm), Paragraph(_inline(val), h2)]
        elif kind == "h3":
            flow += [CondPageBreak(30 * mm), Paragraph(_inline(val), h3)]
        elif kind == "p":
            flow += [Paragraph(_inline(val), body), Spacer(1, 2 * mm)]
        elif kind == "quote":
            flow += [Paragraph(_inline(val), quote), Spacer(1, 2 * mm)]
        elif kind == "ul":
            flow.append(ListFlowable([ListItem(Paragraph(_inline(x), body), leftIndent=12) for x in val],
                                     bulletType="bullet", start="•", leftIndent=12, bulletFontSize=8, bulletColor=ink))
            flow.append(Spacer(1, 2 * mm))
        elif kind == "code":
            # Preformatted non va a capo: si spezzano a mano le righe lunghe (registro, comandi).
            per_line = int((width - 4 * mm) / (0.6 * 7)) - 2    # Courier: 0,6 em per carattere
            wrapped = []
            for ln in _plain(val).splitlines() or [""]:
                wrapped += [ln[k:k + per_line] for k in range(0, max(len(ln), 1), per_line)]
            flow += [Preformatted("\n".join(wrapped), code), Spacer(1, 3 * mm)]
        elif kind == "table" and val:
            n = max(len(r) for r in val)
            size = 8 if n <= 6 else 7.2 if n <= 9 else 6.5
            # una colonna di soli numeri si allinea a destra: le cifre si confrontano in verticale
            nums = [len(val) > 1 and all(re.fullmatch(r"[-–]?[\d.,]*%?", (r + [""] * n)[j]) for r in val[1:])
                    and any((r + [""] * n)[j] for r in val[1:]) for j in range(n)]
            rows = []
            for r, row in enumerate(val):
                cells = []
                for j, c in enumerate(row + [""] * (n - len(row))):
                    cells.append(Paragraph(_inline(c), ParagraphStyle(
                        "c", parent=body, fontName=f["bold" if r == 0 else "light"], fontSize=size, leading=size + 3,
                        alignment=2 if nums[j] else 0)))
                rows.append(cells)
            t = Table(rows, colWidths=_col_widths(val, n, width), repeatRows=1)
            t.setStyle(TableStyle([
                ("LINEBELOW", (0, 0), (-1, 0), 1, ink),
                ("LINEBELOW", (0, 1), (-1, -1), 0.4, HexColor(LINE)),
                ("VALIGN", (0, 0), (-1, 0), "BOTTOM"), ("VALIGN", (0, 1), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (0, -1), 0), ("RIGHTPADDING", (-1, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 3.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]))
            flow += [t, Spacer(1, 4 * mm)]

    logo = ASSETS / "ey-logo.png"

    def page(canvas, d):
        canvas.saveState()
        if logo.is_file():
            first = d.page == 1
            h = (20 if first else 9) * mm
            w = h * 960 / 970
            canvas.drawImage(str(logo), side if first else A4[0] - side - w, A4[1] - (13 * mm) - h, w, h, mask="auto")
        canvas.setFont(f["light"], 7)
        canvas.setFillColor(HexColor(GREY))
        canvas.drawString(side, 10 * mm, _plain(title))
        canvas.drawRightString(A4[0] - side, 10 * mm, str(d.page))
        canvas.restoreState()

    doc.build(flow, onFirstPage=page, onLaterPages=page)
    return buf.getvalue()

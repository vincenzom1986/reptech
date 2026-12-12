"""PDF della documentazione metodologica: è il documento che si firma digitalmente sul portale."""
import base64
import re
import zlib

from app.reptech.core.rdi.pdf import markdown_to_pdf, _blocks, _inline

MD = """# Prova RDI — documentazione metodologica

Esecuzione del 17/12/2026, esito **superati** con `seed 42`.

## Dati in ingresso

| file | nome | sha256 (16) |
|---|---|---|
| train | training.csv | 0123456789abcdef |
| test | test.csv | fedcba9876543210 |

- **Uso dei dati (§2).** Solo training → test ≈ 600 post, ≥ 0 topic.
- Seconda voce con _corsivo_.

> Il task è fallito: ripiego dichiarato.

```
python -m reptech_ml.rdi run --train <training> --out <cartella>
riga 2 & <tag>
```
"""


def _text(pdf: bytes) -> str:
    """Testo grezzo dei flussi di pagina (reportlab: ASCII85 + Flate)."""
    out = []
    for m in re.finditer(rb"stream\r?\n(.*?)\s*endstream", pdf, re.S):
        data = m.group(1).strip()
        try:
            if data.endswith(b"~>"):                       # /ASCII85Decode /FlateDecode
                data = base64.a85decode(data[:-2])
            out.append(zlib.decompress(data).decode("latin-1"))
        except (ValueError, zlib.error):
            out.append(data.decode("latin-1"))
    return "\n".join(out)


def test_blocks_recognises_the_subset_used_by_the_generator():
    kinds = [b[0] for b in _blocks(MD)]
    assert kinds == ["h1", "p", "h2", "table", "ul", "quote", "code"]
    table = next(b for b in _blocks(MD) if b[0] == "table")[1]
    assert table[0] == ["file", "nome", "sha256 (16)"] and len(table) == 3   # separatore saltato
    code = next(b for b in _blocks(MD) if b[0] == "code")[1]
    assert "riga 2 & <tag>" in code


def test_inline_markup_is_escaped_and_converted():
    s = _inline("**grassetto** e `codice <x>` & _corsivo_ → fine")
    assert "<b>grassetto</b>" in s and "&lt;x&gt;" in s and "&amp;" in s and "<i>corsivo</i>" in s
    assert "-&gt;" in s                                   # «→» fuori da cp1252: traslitterato e escapato


def test_markdown_to_pdf_produces_a_valid_pdf_with_the_text():
    pdf = markdown_to_pdf(MD, title="Metodologia")
    assert pdf.startswith(b"%PDF") and pdf.rstrip().endswith(b"%%EOF")
    t = _text(pdf)
    for frag in ("documentazione metodologica", "training.csv", "fedcba9876543210", "ripiego dichiarato",
                 "reptech_ml.rdi run"):
        assert frag in t, frag


def test_long_unbroken_tokens_do_not_break_the_layout():
    md = "# T\n\n| a | b |\n|---|---|\n| " + "x" * 400 + " | " + "{'k': 1, 'v': [1, 2, 3]}" * 20 + " |\n"
    assert markdown_to_pdf(md).startswith(b"%PDF")


def test_methodology_tables_survive_pipes_in_cells():
    """Le parole chiave unite con «|» spezzavano la tabella dei topic in 13 colonne (anche nel .md)."""
    from app.reptech.core.rdi.methodology import _table
    md = _table([{"topic_id": 0, "parole chiave": "conto | mutuo | banca"}])
    rows = next(b for b in _blocks(md) if b[0] == "table")[1]
    assert all(len(r) == 2 for r in rows), rows


def test_third_level_headings_and_stray_hash_lines_do_not_hang():
    from app.reptech.core.rdi.pdf import _blocks, markdown_to_pdf
    md = "## A\n\n### Registro delle correzioni\n\ntesto\n#senza spazio\n"
    assert ("h3", "Registro delle correzioni") in _blocks(md)
    assert any(k == "p" and "#senza spazio" in v for k, v in _blocks(md))
    assert markdown_to_pdf(md).startswith(b"%PDF")

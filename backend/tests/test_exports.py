import io

from openpyxl import load_workbook

from app.exports.csv import mentions_csv
from app.exports.excel import mentions_workbook

ROWS = [
    {"id": 1, "author_handle": "@joe", "text": "love", "channel": "x", "sentiment": 1.0, "reach": 100},
    {"id": 2, "author_handle": "@ann", "text": "hate", "channel": "web", "sentiment": -1.0, "reach": 50},
]
SUMMARY = {"total_mentions": 2, "total_reach": 150, "total_engagement": 0.0,
           "sentiment_breakdown": {"positive": 1, "neutral": 0, "negative": 1, "unknown": 0},
           "channel_breakdown": [{"channel": "x", "volume": 1}, {"channel": "web", "volume": 1}]}
INDICES = {"visibility": {"value": 50.0}, "reputational_impact": {"value": 0.0, "coverage": 1.0}}


def test_mentions_csv_has_header_and_rows():
    data = mentions_csv(ROWS).decode("utf-8")
    lines = data.strip().splitlines()
    assert lines[0].startswith("id,")
    assert "@joe" in data and "@ann" in data
    assert len(lines) == 3  # header + 2


def test_mentions_csv_iter_matches_bulk():
    from app.exports.csv import mentions_csv, mentions_csv_iter
    streamed = b"".join(mentions_csv_iter(iter(ROWS)))
    assert streamed == mentions_csv(ROWS)
    assert streamed.startswith(b"id,")


def test_mentions_csv_iter_yields_progressively():
    """Chunk multipli: l'header non aspetta l'ultima riga (time-to-first-byte)."""
    from app.exports.csv import mentions_csv_iter
    chunks = list(mentions_csv_iter(iter(ROWS * 400)))
    assert len(chunks) > 1
    assert chunks[0].startswith(b"id,")


def test_mentions_workbook_streams_many_rows():
    """write_only: 5k righe senza tenere le celle in RAM; contenuto invariato.

    Le righe si contano iterando invece di leggere `max_row`: in write_only openpyxl
    non scrive l'elemento facoltativo <dimension>, quindi un lettore read_only (che
    non pre-scansiona il foglio) riporta max_row=None. E' un suggerimento del
    formato, non il contenuto: Excel/LibreOffice lo ricalcolano e il conteggio reale
    e' identico nei due modi. `max_row` in modalita' normale resta fissato da
    test_mentions_workbook_has_two_sheets.
    """
    rows = [dict(ROWS[0], id=i) for i in range(5000)]
    wb = load_workbook(io.BytesIO(mentions_workbook(rows, SUMMARY, INDICES)), read_only=True)
    ws = wb["Mentions"]
    assert [c.value for c in next(ws.rows)][0] == "id"
    assert sum(1 for _ in ws.rows) == 5001  # header + 5000
    wb.close()


def test_mentions_workbook_has_two_sheets():
    wb = load_workbook(io.BytesIO(mentions_workbook(ROWS, SUMMARY, INDICES)))
    assert wb.sheetnames == ["Mentions", "Summary"]
    ws = wb["Mentions"]
    assert ws.cell(row=1, column=1).value == "id"
    assert ws.max_row == 3  # header + 2
    summary_text = "\n".join(str(c.value) for row in wb["Summary"].iter_rows() for c in row if c.value)
    assert "Visibilità" in summary_text or "Visibilita" in summary_text
    assert "150" in summary_text  # total reach

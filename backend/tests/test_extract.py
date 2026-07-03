import io
import zipfile

import polars as pl

from app.ingest.extract import ExtractedFile, extract_files, read_dataframe, _header_row_index


def _make_xlsx(path: str) -> None:
    """Build a minimal valid .xlsx file using only stdlib zipfile (no xlsxwriter/openpyxl needed)."""
    import zipfile as zf

    buf = io.BytesIO()
    with zf.ZipFile(buf, "w", zf.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            '<Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/>'
            '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
            "</Types>"
        ))
        z.writestr("_rels/.rels", (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            "</Relationships>"
        ))
        z.writestr("xl/_rels/workbook.xml.rels", (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings" Target="sharedStrings.xml"/>'
            '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
            "</Relationships>"
        ))
        z.writestr("xl/workbook.xml", (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
            ' xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            "<sheets><sheet name=\"Sheet1\" sheetId=\"1\" r:id=\"rId1\"/></sheets>"
            "</workbook>"
        ))
        # Shared strings: index 0=Author, 1=Likes, 2=@joe
        z.writestr("xl/sharedStrings.xml", (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="3" uniqueCount="3">'
            "<si><t>Author</t></si><si><t>Likes</t></si><si><t>@joe</t></si>"
            "</sst>"
        ))
        z.writestr("xl/styles.xml", (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<fonts count="1"><font><sz val="11"/></font></fonts>'
            '<fills count="2"><fill><patternFill patternType="none"/></fill>'
            '<fill><patternFill patternType="gray125"/></fill></fills>'
            '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
            '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
            '<cellXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/></cellXfs>'
            "</styleSheet>"
        ))
        # Sheet: row1 = headers (shared strings), row2 = @joe (shared string), 5 (number)
        z.writestr("xl/worksheets/sheet1.xml", (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            "<sheetData>"
            '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
            '<row r="2"><c r="A2" t="s"><v>2</v></c><c r="B2"><v>5</v></c></row>'
            "</sheetData></worksheet>"
        ))
    with open(path, "wb") as f:
        f.write(buf.getvalue())


def test_extract_plain_csv_sniffs_delimiter(tmp_path):
    data = b"Author;Message\n@joe;love it\n"
    files = extract_files([("export.csv", data)], str(tmp_path))
    assert len(files) == 1
    ef = files[0]
    assert ef.file_format == "csv"
    assert ef.delimiter == ";"
    df = read_dataframe(ef)
    assert df.columns == ["Author", "Message"]
    assert df.to_dicts()[0] == {"Author": "@joe", "Message": "love it"}


def test_extract_zip_yields_inner_files(tmp_path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("a.csv", "Author,Message\n@joe,hi\n")
        zf.writestr("b.csv", "Author,Message\n@ann,yo\n")
    files = extract_files([("bundle.zip", buf.getvalue())], str(tmp_path))
    names = sorted(f.filename for f in files)
    assert names == ["a.csv", "b.csv"]


def test_extract_skips_unsupported_files(tmp_path):
    files = extract_files([("readme.md", b"# hi")], str(tmp_path))
    assert files == []


def test_read_excel_returns_string_columns(tmp_path):
    """read_dataframe on an xlsx casts all columns to Utf8 (string)."""
    xlsx_path = str(tmp_path / "x.xlsx")
    _make_xlsx(xlsx_path)
    ef = ExtractedFile(
        filename="x.xlsx",
        file_format="xlsx",
        encoding=None,
        delimiter=None,
        staging_path=xlsx_path,
    )
    df = read_dataframe(ef)
    assert df.columns == ["Author", "Likes"]
    assert all(dtype == pl.Utf8 for dtype in df.dtypes), (
        f"Expected all Utf8, got {df.dtypes}"
    )


def test_header_row_index_normal_file_is_zero():
    # File normale: header in riga 0 (stesse celle dei dati) -> nessun salto.
    assert _header_row_index([50, 50, 50]) == 0


def test_header_row_index_brandwatch_xlsx_preamble():
    # BW xlsx: 7 righe meta (1-2 celle), header riga 7 (147), dati ~51.
    assert _header_row_index([1, 2, 2, 2, 2, 2, 2, 147, 51, 52]) == 7


def test_header_row_index_brandwatch_csv_preamble():
    # BW csv: 8 righe meta + 1 vuota, header riga 9 (136 campi).
    assert _header_row_index([1, 2, 2, 2, 2, 2, 2, 2, 0, 136, 136]) == 9


def test_header_row_index_empty_and_zero():
    assert _header_row_index([]) == 0
    assert _header_row_index([0, 0]) == 0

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


def _make_xlsx_grid(path: str, rows: list[list]) -> None:
    """Costruisce un vero xlsx da una griglia di righe (openpyxl, gia' dipendenza)."""
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    for r in rows:
        ws.append(r)
    wb.save(path)


_BW_XLSX_ROWS = [
    ["Mention Data Export"],
    ["Mentions", "1 to 5000 of 15546"],
    ["Project Id", "123"],
    ["Query Id", "[1, 2]"],
    ["Start Date", "Thu Jul 03"],
    ["End Date", "Fri Jul 03"],
    ["Xpage Type", "[news]"],
    [None, "Date", "Full Text", "Sentiment", "Page Type", "Reach", "Reach"],
    ["1", "2026-07-03", "ciao mondo", "positive", "twitter", "10", "20"],
    ["2", "2026-07-03", "altro post", "negative", "facebook", "5", "7"],
]


def test_read_excel_skips_brandwatch_preamble(tmp_path):
    xlsx_path = str(tmp_path / "bw.xlsx")
    _make_xlsx_grid(xlsx_path, _BW_XLSX_ROWS)
    ef = ExtractedFile("bw.xlsx", "xlsx", None, None, xlsx_path)
    df = read_dataframe(ef)
    # header vero (riga 7): cella vuota -> __UNNAMED__0, "Reach" duplicato -> Reach_2
    assert df.columns == ["__UNNAMED__0", "Date", "Full Text", "Sentiment", "Page Type", "Reach", "Reach_2"]
    assert df.height == 2
    assert df.to_dicts()[0]["Full Text"] == "ciao mondo"
    assert any("saltate 7 righe" in w for w in ef.warnings)


def test_read_excel_without_preamble_unchanged(tmp_path):
    xlsx_path = str(tmp_path / "plain.xlsx")
    _make_xlsx_grid(xlsx_path, [["Author", "Message"], ["@joe", "hi"]])
    ef = ExtractedFile("plain.xlsx", "xlsx", None, None, xlsx_path)
    df = read_dataframe(ef)
    assert df.columns == ["Author", "Message"]
    assert ef.warnings == []


_BW_CSV = (
    '"Mention Data Export"\n'
    '"Mentions","1 to 5000 of 15546"\n'
    '"Project Id","123"\n'
    '"Query Id","[1, 2]"\n'
    '"Start Date","Thu Jul 03"\n'
    '"End Date","Fri Jul 03"\n'
    '"Xpage Type","[news]"\n'
    '"Extra","meta"\n'
    "\n"
    '"","Date","Full Text","Sentiment","Page Type"\n'
    '"1","2026-07-03","ciao","positive","twitter"\n'
    '"2","2026-07-03","altro","negative","facebook"\n'
)


def test_read_csv_skips_brandwatch_preamble(tmp_path):
    files = extract_files([("bw.csv", _BW_CSV.encode("utf-8"))], str(tmp_path))
    assert len(files) == 1
    ef = files[0]
    assert ef.file_format == "csv"
    df = read_dataframe(ef)
    assert df.columns == ["__UNNAMED__0", "Date", "Full Text", "Sentiment", "Page Type"]
    assert df.height == 2
    assert df.to_dicts()[1]["Sentiment"] == "negative"
    assert any("saltate 9 righe" in w for w in ef.warnings)


def test_read_csv_without_preamble_no_warning(tmp_path):
    files = extract_files([("plain.csv", b"Author,Message\n@joe,hi\n")], str(tmp_path))
    ef = files[0]
    df = read_dataframe(ef)
    assert df.columns == ["Author", "Message"]
    assert ef.warnings == []


def test_csv_extension_with_xlsx_content_staged_as_xlsx(tmp_path):
    # Brandwatch a volte consegna un xlsx con estensione .csv (bytes PK + xl/).
    real_xlsx = str(tmp_path / "make.xlsx")
    _make_xlsx_grid(real_xlsx, [["Author", "Message"], ["@joe", "hi"]])
    data = open(real_xlsx, "rb").read()
    files = extract_files([("mentions (2).csv", data)], str(tmp_path / "staging"))
    assert len(files) == 1
    ef = files[0]
    assert ef.file_format == "xlsx"
    assert any("contenuto Excel" in w for w in ef.warnings)
    df = read_dataframe(ef)
    assert df.columns == ["Author", "Message"]


def test_zip_of_csv_named_csv_not_sniffed_as_xlsx(tmp_path):
    # Un PK SENZA xl/ (zip di csv rinominato) NON deve diventare xlsx.
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("inner.csv", "A,B\n1,2\n")
    files = extract_files([("weird.csv", buf.getvalue())], str(tmp_path))
    assert len(files) == 1
    assert files[0].file_format != "xlsx"


_BW_CSV_DUP_HEADER = (
    '"Mention Data Export"\n'
    '"Mentions","1 to 5000 of 15546"\n'
    '"Project Id","123"\n'
    '"Query Id","[1, 2]"\n'
    '"Start Date","Thu Jul 03"\n'
    '"End Date","Fri Jul 03"\n'
    '"Xpage Type","[news]"\n'
    '"Extra","meta"\n'
    "\n"
    '"","Date","Full Text","Sentiment","Reach","Reach"\n'
    '"1","2026-07-03","ciao","positive","10","20"\n'
    '"2","2026-07-03","altro","negative","5","7"\n'
)


def test_read_csv_duplicate_header_names_match_xlsx_convention(tmp_path):
    # La riga header ha "Reach" ripetuto: il csv deve dedup con la STESSA
    # convenzione dell'xlsx (Reach_2), non con quella interna di pl.read_csv
    # (Reach_duplicated_0), altrimenti mapping/fingerprint divergono per formato.
    files = extract_files([("bw_dup.csv", _BW_CSV_DUP_HEADER.encode("utf-8"))], str(tmp_path))
    assert len(files) == 1
    ef = files[0]
    df = read_dataframe(ef)
    assert df.columns == ["__UNNAMED__0", "Date", "Full Text", "Sentiment", "Reach", "Reach_2"]
    assert df.height == 2


def test_extract_bad_zip_pk_bytes_as_csv_falls_back_to_delimited(tmp_path):
    # Bytes che iniziano con la firma PK ma non sono uno zip valido: _looks_like_xlsx
    # deve intercettare BadZipFile e restituire False, non far esplodere lo staging.
    data = b"PK\x03\x04garbage-not-a-zip"
    files = extract_files([("broken.csv", data)], str(tmp_path))
    assert len(files) == 1
    ef = files[0]
    assert ef.file_format != "xlsx"
    df = read_dataframe(ef)
    assert df is not None


_BW_CSV_SEMICOLON_PREAMBLE = (
    '"Mention Data Export";""\n'
    '"Mentions";"1 to 5000 of 15546"\n'
    '"Project Id";"123"\n'
    '"Query Id";"[1, 2]"\n'
    '"Start Date";"Thu Jul 03"\n'
    '"End Date";"Fri Jul 03"\n'
    "\n"
    '"";"Date";"Full Text";"Sentiment"\n'
    '"1";"2026-07-03";"ciao";"positive"\n'
    '"2";"2026-07-03";"altro";"negative"\n'
)


def test_read_csv_skips_preamble_with_semicolon_delimiter(tmp_path):
    # Verifica che il conteggio-celle per il rilevamento header usi ef.delimiter
    # (non "," hardcoded): preambolo + header + dati tutti a ";".
    files = extract_files([("bw_semicolon.csv", _BW_CSV_SEMICOLON_PREAMBLE.encode("utf-8"))], str(tmp_path))
    assert len(files) == 1
    ef = files[0]
    assert ef.delimiter == ";"
    df = read_dataframe(ef)
    assert df.columns == ["__UNNAMED__0", "Date", "Full Text", "Sentiment"]
    assert df.height == 2
    assert df.to_dicts()[0]["Full Text"] == "ciao"
    assert any("saltate 7 righe" in w for w in ef.warnings)


def test_read_excel_peek_uses_first_sheet_not_active(tmp_path):
    # Workbook multi-foglio: la tab ATTIVA non e' il primo foglio (stato normale
    # dopo un salvataggio da Excel). polars legge sempre il PRIMO foglio; il peek
    # deve guardare lo stesso foglio, altrimenti il preambolo sul primo foglio
    # non viene rilevato (h=0 silenzioso, header corrotto senza warning).
    from openpyxl import Workbook

    wb = Workbook()
    ws1 = wb.active  # primo foglio: preambolo BW + header vero
    for row in [
        ["Mention Data Export"],
        ["Mentions", "1 to 5000 of 15546"],
        ["Project Id", "123"],
        ["Query Id", "[1, 2]"],
        ["Start Date", "Thu Jul 03"],
        ["End Date", "Fri Jul 03"],
        ["Xpage Type", "[news]"],
        [None, "Date", "Full Text", "Sentiment"],
        ["1", "2026-07-03", "ciao mondo", "positive"],
        ["2", "2026-07-03", "altro post", "negative"],
    ]:
        ws1.append(row)
    ws2 = wb.create_sheet("Note")  # secondo foglio SENZA preambolo
    ws2.append(["A", "B"])
    ws2.append(["1", "2"])
    wb.active = 1  # tab selezionata = secondo foglio
    path = str(tmp_path / "multi.xlsx")
    wb.save(path)

    ef = ExtractedFile("multi.xlsx", "xlsx", None, None, path)
    df = read_dataframe(ef)
    assert df.columns == ["__UNNAMED__0", "Date", "Full Text", "Sentiment"]
    assert df.height == 2
    assert any("saltate 7 righe" in w for w in ef.warnings)


_BW_XLSX_ROWS_BLANK = [
    ["Mention Data Export"],
    ["Project Id", "123"],
    [],
    [None, "Date", "Full Text", "Sentiment"],
    ["1", "2026-07-03", "ciao mondo", "positive"],
    ["2", "2026-07-03", "altro post", "negative"],
]


def test_read_excel_preamble_with_blank_row(tmp_path):
    # Calamine (pl.read_excel) scarta le righe completamente vuote del foglio;
    # openpyxl (il peek) no. Con una riga vuota nel preambolo, un indice header
    # calcolato SOLO sul peek disindicizza nel frame calamine (header scambiato
    # per una riga dati, una riga dati persa). Il fix ricalcola l'indice sul
    # frame calamine stesso prima di tagliare/rinominare.
    xlsx_path = str(tmp_path / "bw_blank.xlsx")
    _make_xlsx_grid(xlsx_path, _BW_XLSX_ROWS_BLANK)
    ef = ExtractedFile("bw_blank.xlsx", "xlsx", None, None, xlsx_path)
    df = read_dataframe(ef)
    assert df.columns == ["__UNNAMED__0", "Date", "Full Text", "Sentiment"]
    assert df.height == 2
    assert df.to_dicts()[0]["Full Text"] == "ciao mondo"
    assert any("Rilevato preambolo" in w for w in ef.warnings)


def test_read_excel_leading_blank_row_normal_file(tmp_path):
    # Una riga vuota in testa a un file altrimenti NORMALE (nessun vero
    # preambolo) non deve corrompere l'header: calamine la scarta gia' da
    # sola, quindi il "sospetto" del peek openpyxl e' un falso allarme che va
    # riverificato sul frame calamine prima di tagliare qualcosa.
    xlsx_path = str(tmp_path / "leading_blank.xlsx")
    _make_xlsx_grid(xlsx_path, [[], ["Author", "Message"], ["@joe", "hi"]])
    ef = ExtractedFile("leading_blank.xlsx", "xlsx", None, None, xlsx_path)
    df = read_dataframe(ef)
    assert df.columns == ["Author", "Message"]
    assert df.height == 1
    assert df.to_dicts()[0] == {"Author": "@joe", "Message": "hi"}


def test_read_excel_peek_failure_falls_back_to_calamine(tmp_path, monkeypatch):
    # Alcuni export reali (Brandwatch "Mention Data Export") hanno uno stylesheet
    # non standard che manda in IndexError openpyxl STESSO, mentre calamine li
    # legge senza problemi. Se il peek fallisce, il preambolo deve comunque
    # essere rilevato dal percorso calamine (h_peek=1 "sospetto" -> h2 dal raw).
    import app.ingest.extract as extract_mod

    def _boom(*args, **kwargs):
        raise IndexError("0 is out of range")

    monkeypatch.setattr(extract_mod, "load_workbook", _boom)
    xlsx_path = str(tmp_path / "bw.xlsx")
    _make_xlsx_grid(xlsx_path, _BW_XLSX_ROWS)
    ef = ExtractedFile("bw.xlsx", "xlsx", None, None, xlsx_path)
    df = read_dataframe(ef)
    assert df.columns == ["__UNNAMED__0", "Date", "Full Text", "Sentiment", "Page Type", "Reach", "Reach_2"]
    assert df.height == 2
    assert any("saltate 7 righe" in w for w in ef.warnings)


def test_read_excel_peek_failure_normal_file_still_reads(tmp_path, monkeypatch):
    # Peek rotto su file NORMALE (senza preambolo): h2==0 sul frame calamine ->
    # rilettura normale, nessun warning, dati intatti.
    import app.ingest.extract as extract_mod

    def _boom(*args, **kwargs):
        raise IndexError("0 is out of range")

    monkeypatch.setattr(extract_mod, "load_workbook", _boom)
    xlsx_path = str(tmp_path / "plain.xlsx")
    _make_xlsx_grid(xlsx_path, [["Author", "Message"], ["@joe", "hi"]])
    ef = ExtractedFile("plain.xlsx", "xlsx", None, None, xlsx_path)
    df = read_dataframe(ef)
    assert df.columns == ["Author", "Message"]
    assert df.height == 1
    assert ef.warnings == []

import io
import zipfile

from app.ingest.extract import extract_files, read_dataframe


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

"""Set di sviluppo del tono e report generato (RF-SOCIAL-QUAL-001)."""
from collections import Counter
from pathlib import Path

from app.reptech.core.tone import TONE_IDS
from reptech_ml import tone_eval

DOC = Path(__file__).resolve().parents[2] / "docs" / "reptech" / "tono-validazione-sviluppo.md"


def test_devset_is_balanced_masked_and_labelled():
    rows = tone_eval.load()
    assert Counter(r["tono"] for r in rows) == {t: 8 for t in TONE_IDS}
    assert all("[ENTE_TARGET]" in r["testo"] for r in rows)          # mai nomi reali
    assert len({r["id"] for r in rows}) == len(rows)


def test_report_in_sync_with_rules():
    """Il report pubblicato deve corrispondere alle regole attuali: cambiare le regole ⇒ rigenerarlo."""
    assert DOC.read_text(encoding="utf-8") == tone_eval.render(tone_eval.measure(tone_eval.load())), (
        "report disallineato: cd ml && python -m reptech_ml.tone_eval > ../docs/reptech/tono-validazione-sviluppo.md")


def test_xlsx_export_for_monitoring(tmp_path):
    from openpyxl import load_workbook
    p = tmp_path / "t.xlsx"
    assert tone_eval.main(["--xlsx", str(p)]) == 0
    rows = list(load_workbook(p).active.iter_rows(values_only=True))
    assert rows[0] == ("testo", "fonte", "sentiment", "tono") and len(rows) == 65

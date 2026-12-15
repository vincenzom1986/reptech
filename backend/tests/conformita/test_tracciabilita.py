from tests.conformita.tracciabilita import tabella


def test_tabella_conta_esiti_e_segnala_i_requisiti_senza_prove():
    esiti = {"RF-A-001": {"superate": 2, "fallite": 0, "saltate": 0},
             "RF-A-002": {"superate": 1, "fallite": 1, "saltate": 0}}
    righe = tabella(esiti, attesi=["RF-A-001", "RF-A-002", "RF-A-003"])
    assert righe == [("RF-A-001", 2, 2, 0, 0, "ok"),
                     ("RF-A-002", 2, 1, 1, 0, "FALLITO"),
                     ("RF-A-003", 0, 0, 0, 0, "SENZA PROVE")]


def test_tabella_riporta_anche_i_requisiti_non_attesi():
    righe = tabella({"RF-Z-009": {"superate": 1, "fallite": 0, "saltate": 0}}, attesi=[])
    assert righe == [("RF-Z-009", 1, 1, 0, 0, "ok")]


def test_i_requisiti_news_sono_attesi():
    from tests.conformita.tracciabilita import ATTESI
    assert [r for r in ATTESI if r.startswith("RF-NEWS-")] == [f"RF-NEWS-OBB-{n:03d}" for n in range(2, 7)]


def test_i_requisiti_della_dashboard_sono_attesi():
    from tests.conformita.tracciabilita import ATTESI
    assert [r for r in ATTESI if r.startswith("RF-WEB-DASH-") and r != "RF-WEB-DASH-SOC-OBB-009"] == [
        "RF-WEB-DASH-GEN-OBB-002", "RF-WEB-DASH-VIS-OBB-001", "RF-WEB-DASH-VIS-OBB-002",
        "RF-WEB-DASH-VIS-OBB-003", "RF-WEB-DASH-VIS-OBB-004"]

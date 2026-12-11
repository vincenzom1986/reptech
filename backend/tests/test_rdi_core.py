"""Motore della prova RDI: tassonomia, dataset, CSV di consegna, validatore §7, metriche §8."""
from __future__ import annotations

import io
import json

import pytest
from openpyxl import Workbook

from app.reptech.core.rdi import dataset as D
from app.reptech.core.rdi import metrics as M
from app.reptech.core.rdi import validate as V
from app.reptech.core.rdi import writer as W
from app.reptech.core.rdi.taxonomy import TaxonomyError, load_taxonomy, parse_taxonomy

FLAT = [
    {"nome": "Credito ai consumatori", "tipo": "Macro-topic", "parent_is_a": None, "propagazione": False},
    {"nome": "Prestito personale", "tipo": "Specificazione", "parent_is_a": "Credito ai consumatori",
     "propagazione": True},
    {"nome": "Cessione del quinto", "tipo": "Specificazione", "parent_is_a": "Credito ai consumatori",
     "propagazione": False},
    {"nome": "Costi, spese e commissioni", "tipo": "Macro-topic", "parent_is_a": None, "propagazione": False},
    {"nome": "Informativa precontrattuale", "tipo": "Macro-topic", "parent_is_a": None, "propagazione": False},
    {"nome": "Conti correnti", "tipo": "Macro-topic", "parent_is_a": None, "propagazione": False},
    {"nome": "Home banking", "tipo": "Specificazione", "parent_is_a": "Conti correnti", "propagazione": "sì"},
    {"nome": "Truffe", "tipo": "Macro-topic", "parent_is_a": None, "propagazione": False},
]


@pytest.fixture
def tax():
    return parse_taxonomy(FLAT)


# --- tassonomia --------------------------------------------------------------------------------

def test_flat_list_with_italian_fields(tax):
    assert tax.names[0] == "Credito ai consumatori"
    assert tax.node("Prestito personale").parent == "Credito ai consumatori"
    assert tax.node("Prestito personale").propagate is True
    assert tax.node("Cessione del quinto").propagate is False
    assert tax.node("Home banking").propagate is True          # "sì" → true
    assert tax.summary()["macro_topic"] == 5


def test_container_english_fields_and_parent_by_id():
    raw = {"version": "1", "topics": [
        {"id": "T1", "name": "Mutui", "parent": None, "propagation": "false"},
        {"id": "T2", "name": "Surroga", "parent": "T1", "propagation": "true"},
    ]}
    tax = parse_taxonomy(raw)
    assert tax.node("Surroga").parent == "Mutui"
    assert tax.required_ancestors("Surroga") == ["Mutui"]
    assert tax.resolve("t2") == "Surroga"                       # id come alias


def test_nested_children_and_name_map():
    nested = [{"nome": "Carte", "specificazioni": [
        {"nome": "Carte di credito", "propagazione": True},
        {"nome": "Carte prepagate", "propagazione": False}]}]
    tax = parse_taxonomy(nested)
    assert tax.node("Carte di credito").parent == "Carte"
    assert tax.close(["Carte di credito"]) == ["Carte", "Carte di credito"]
    by_name = {"Carte": {"parent_is_a": None, "propagazione": False},
               "Carte di credito": {"parent_is_a": "Carte", "propagazione": True}}
    assert parse_taxonomy(by_name).close(["carte di credito"]) == ["Carte", "Carte di credito"]


def test_field_map_override_and_implicit_parent():
    raw = [{"etichetta_x": "Bonifici", "padre_x": "Pagamenti", "prop_x": 1}]
    tax = parse_taxonomy(raw, {"name": "etichetta_x", "parent": "padre_x", "propagate": "prop_x"})
    assert tax.names == ["Bonifici", "Pagamenti"]               # genitore citato e aggiunto
    assert any("non elencato" in w for w in tax.warnings)
    assert tax.close(["Bonifici"]) == ["Bonifici", "Pagamenti"]


def test_multilevel_propagation_chain():
    raw = [{"nome": "A"}, {"nome": "B", "parent_is_a": "A", "propagazione": True},
           {"nome": "C", "parent_is_a": "B", "propagazione": True},
           {"nome": "D", "parent_is_a": "B", "propagazione": False}]
    tax = parse_taxonomy(raw)
    assert tax.required_ancestors("C") == ["B", "A"]
    assert tax.required_ancestors("D") == []


def test_errors_duplicates_cycles_and_missing_name():
    with pytest.raises(TaxonomyError, match="duplicato"):
        parse_taxonomy([{"nome": "X"}, {"nome": " x "}])
    with pytest.raises(TaxonomyError, match="ciclo"):
        parse_taxonomy([{"nome": "A", "parent_is_a": "B", "propagazione": True},
                        {"nome": "B", "parent_is_a": "A", "propagazione": True}])
    with pytest.raises(TaxonomyError, match="denominazione"):
        parse_taxonomy([{"descrizione": "senza nome"}])
    with pytest.raises(TaxonomyError, match="JSON"):
        load_taxonomy(b"{not json")


def test_load_taxonomy_bytes_with_bom():
    tax = load_taxonomy(b"\xef\xbb\xbf" + json.dumps(FLAT).encode())
    assert len(tax.names) == len(FLAT)


def test_finalize_propagates_dedups_and_caps_at_five(tax):
    # tolleranza su maiuscole/spazi, nessun duplicato, genitore aggiunto
    assert tax.finalize(["prestito  personale", "Prestito personale"]) == [
        "Credito ai consumatori", "Prestito personale"]
    # il macro non porta con sé le specificazioni
    assert tax.finalize(["Credito ai consumatori"]) == ["Credito ai consumatori"]
    # etichette ignote scartate
    assert tax.finalize(["Inventato"]) == []
    # limite 5 compresi i genitori: il candidato che sfora viene scartato per intero
    scores = {"Prestito personale": 0.9, "Home banking": 0.8, "Truffe": 0.7,
              "Costi, spese e commissioni": 0.6, "Informativa precontrattuale": 0.5}
    out = tax.finalize(scores)
    assert len(out) == 5
    assert "Informativa precontrattuale" not in out
    assert not tax.violations(out)


def test_violations(tax):
    assert tax.violations(["Prestito personale"]) == [
        "'Prestito personale' richiede anche 'Credito ai consumatori' (propagazione)"]
    assert tax.violations(["Cessione del quinto"]) == []
    assert any("duplicate" in v for v in tax.violations(["Truffe", "Truffe"]))
    assert any("non presente" in v for v in tax.violations(["Boh"]))


# --- dataset -----------------------------------------------------------------------------------

def test_read_semicolon_quoted_csv_with_pipe_topics(tax):
    data = ('"id";"testo";"sentiment";"topic"\n'
            '"1";"Ottimo servizio; grazie";"positivo";"Informativa precontrattuale"\n'
            '"2";"Rata del prestito ""assurda""";"negativo";"Credito ai consumatori|Prestito personale"\n'
            '"3";"Boh";"neutro";""\n').encode()
    t = D.read_table(data, "train.csv")
    assert t.delimiter == ";"
    ds = D.load_training(t, tax)
    assert ds.columns == {"id": "id", "text": "testo", "sentiment": "sentiment", "topic": "topic"}
    assert ds.records[1].text == 'Rata del prestito "assurda"'
    assert ds.records[1].topics == ["Credito ai consumatori", "Prestito personale"]
    assert ds.records[2].topics == []
    assert ds.issues == []


def test_read_comma_csv_bom_and_cp1252():
    t = D.read_table("﻿id,text\nA1,perché sì\n".encode("utf-8"), "x.csv")
    assert t.header == ["id", "text"] and t.rows[0]["text"] == "perché sì"
    t2 = D.read_table("id;testo\n1;caffè\n".encode("cp1252"), "x.csv")
    assert t2.rows[0]["testo"] == "caffè" and t2.encoding == "cp1252"


def test_xlsx_ids_stay_integers_as_strings():
    wb = Workbook()
    ws = wb.active
    ws.append(["ID", "Testo"])
    ws.append([7, "primo"])
    ws.append([12.0, "secondo"])
    buf = io.BytesIO()
    wb.save(buf)
    ds = D.load_test(D.read_table(buf.getvalue(), "test.xlsx"))
    assert ds.ids == ["7", "12"]


def test_json_dataset_and_list_topics(tax):
    data = json.dumps([{"id": "a", "text": "x", "sentiment": "Negative",
                        "topic": ["Home banking", "Conti correnti"]}]).encode()
    ds = D.load_training(D.read_table(data, "t.json"), tax)
    assert ds.records[0].sentiment == "negativo"
    assert ds.records[0].topics == ["Home banking", "Conti correnti"]


def test_column_detection_by_content(tax):
    data = ('"k";"body";"pol";"lab"\n'
            '"p1";"un testo abbastanza lungo da essere il testo";"positivo";"Truffe"\n'
            '"p2";"un altro testo lungo per la colonna testo";"negativo";"Conti correnti"\n').encode()
    ds = D.load_training(D.read_table(data, "t.csv"), tax)
    assert ds.columns == {"id": "k", "text": "body", "sentiment": "pol", "topic": "lab"}


def test_issues_are_reported_not_fixed(tax):
    data = ('id;testo;sentiment;topic\n'
            '1;a;positivo;Prestito personale\n'
            '1;b;felice;Inventato\n'
            ';c;neutro;\n').encode()
    ds = D.load_training(D.read_table(data, "t.csv"), tax)
    joined = "\n".join(ds.issues)
    assert "duplicato" in joined and "id vuoto" in joined
    assert "'felice'" in joined and "'Inventato'" in joined
    assert "propagazione" in joined                       # gold non chiuso: segnalato
    assert ds.records[0].topics == ["Prestito personale"]  # non corretto in silenzio


def test_columns_not_found_raises():
    with pytest.raises(D.DatasetError, match="colonne non riconosciute"):
        D.load_test(D.read_table(b"x\n\n", "t.csv"))


# --- CSV di consegna + validatore -------------------------------------------------------------

def test_writer_matches_spec_example(tmp_path):
    rows = W.classification_rows(["1", "2", "3"], ["positivo", "negativo", "neutro"],
                                 [["Informativa precontrattuale"], ["Credito ai consumatori", "Prestito personale"], []])
    W.write_all(tmp_path, classification=rows)
    assert (tmp_path / W.CLASSIFICATION_FILE).read_text("utf-8") == (
        '"id";"sentiment";"topic"\n'
        '"1";"positivo";"Informativa precontrattuale"\n'
        '"2";"negativo";"Credito ai consumatori|Prestito personale"\n'
        '"3";"neutro";""\n')


def test_valid_outputs_pass_all_checks(tmp_path, tax):
    ids = ["1", "2", "3"]
    W.write_all(tmp_path,
                classification=W.classification_rows(ids, ["positivo", "negativo", "neutro"],
                                                      [["Truffe"], tax.finalize(["Prestito personale"]), []]),
                assignments=[("1", 0), ("2", 1), ("3", -1)],
                topics=[(0, 'Topic "zero"', ["a", "b", "b"]), (1, "Uno", ["c"])])
    checks = V.check_all(tmp_path, ids, tax)
    assert all(c.ok for c in checks), [c.errors for c in checks]
    assert checks[1].stats["outlier"] == 1
    assert (tmp_path / W.TOPICS_FILE).read_text("utf-8").splitlines()[1] == '"0";"Topic ""zero""";"a|b"'


def test_validator_catches_structural_errors(tmp_path, tax):
    (tmp_path / W.CLASSIFICATION_FILE).write_text(
        '"id";"sentiment";"topic"\n"1";"felice";"Prestito personale"\n"1";"neutro";""\n9;"neutro";""\n', "utf-8")
    (tmp_path / W.ASSIGNMENTS_FILE).write_text('"id";"topic_id"\n"1";"5"\n"2";"x"\n', "utf-8")
    (tmp_path / W.TOPICS_FILE).write_text('"topic_id";"nome_topic";"parole_chiave"\n"0";"";"a|a"\n', "utf-8")
    c, a, t = V.check_all(tmp_path, ["1", "2"], tax)
    ce = "\n".join(c.errors)
    assert "doppi apici" in ce and "sentiment non ammesso" in ce and "duplicati" in ce
    assert "propagazione" in ce and "mancanti" in ce
    ae = "\n".join(a.errors)
    assert "non descritto" in ae and "non valido" in ae
    te = "\n".join(t.errors)
    assert "nome_topic vuoto" in te and "duplicate" in te


def test_validator_missing_files_and_bom(tmp_path, tax):
    (tmp_path / W.CLASSIFICATION_FILE).write_bytes(b"\xef\xbb\xbf" + W.to_csv_bytes(W.CLASSIFICATION_HEADER, []))
    c, a, t = V.check_all(tmp_path, [], tax)
    assert any("BOM" in e for e in c.errors)
    assert a.errors == ["file assente"] and t.errors == ["file assente"]


# --- metriche -----------------------------------------------------------------------------------

def test_sentiment_metrics():
    m = M.sentiment_metrics(["negativo", "negativo", "positivo", "neutro"],
                            ["negativo", "neutro", "positivo", "negativo"])
    assert m["neg_precision"] == pytest.approx(50.0)
    assert m["neg_recall"] == pytest.approx(50.0)
    assert m["accuracy"] == pytest.approx(50.0)
    assert m["macro_f1"] == pytest.approx((50 + 100 + 0) / 3)


def test_topic_metrics_hamming_and_unclassified():
    labels = ["A", "B", "C", "D"]
    gold = [["A"], ["A", "B"], [], ["C"]]
    pred = [["A"], ["A"], [], []]
    m = M.topic_metrics(gold, pred, labels)
    assert m["hamming_loss"] == pytest.approx(100 * 2 / 16)
    assert m["misclassification_rate"] == pytest.approx(50.0)
    assert m["unclassified_rate"] == pytest.approx(50.0)
    assert m["unclassified_rate_su_golden_con_topic"] == pytest.approx(100 / 3)
    assert m["subset_accuracy"] == pytest.approx(50.0)

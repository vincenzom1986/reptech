import pytest
from openpyxl import Workbook, load_workbook

from reptech_ml.eval.harness import HarnessCheckError, run, simulate_rdi
from reptech_ml.eval.predictors import FakePredictor
from reptech_ml.eval.text import tokenize

FN, N, NE, P, FP = "fortemente negativo", "negativo", "neutro", "positivo", "fortemente positivo"


def _xlsx(path, header, rows):
    wb = Workbook()
    ws = wb.active
    ws.append(header)
    for r in rows:
        ws.append(r)
    wb.save(path)
    return path


GOLD_ROWS = [
    ["[ENTE_TARGET] truffa sul conto, vergogna", "u1", "post", FN, "truffe"],
    ["[ENTE_TARGET] app lenta oggi", "u2", "post", N, "app"],
    ["[ENTE_TARGET] apre sabato?", "u3", "post", NE, "__none__"],
    ["[ENTE_TARGET] mutuo ok grazie", "u4", "news", P, "mutui"],
    ["[ENTE_TARGET] la migliore", "u5", "post", FP, "__none__"],
]
HEADER = ["testo", "uid", "fonte", "sentiment_atteso", "topic_atteso"]
SCORE = {FN: -0.8, N: -0.4, NE: 0.0, P: 0.4, FP: 0.8}


def perfect_sentiment():
    gold = {r[0]: r[3] for r in GOLD_ROWS}
    return FakePredictor("sentiment", lambda t, e: {"sentiment": gold[t], "score": SCORE[gold[t]],
                                                    "evidence": "fake"})


def test_output_preserves_input_and_appends_columns(tmp_path):
    src = _xlsx(tmp_path / "in.xlsx", HEADER + ["extra"], [r + ["x"] for r in GOLD_ROWS[:2]] + [[None] * 6]
                + [r + [None] for r in GOLD_ROWS[2:]])
    res = run(src, tmp_path / "out.xlsx", perfect_sentiment(), gold_col="sentiment_atteso")
    ws = load_workbook(tmp_path / "out.xlsx").worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    assert list(rows[0]) == HEADER + ["extra", "sentiment_giudizio", "sentiment_score", "evidenze"]
    assert rows[1][:6] == tuple(GOLD_ROWS[0] + ["x"])           # input intatto
    assert rows[3][6] is None                                   # riga vuota resta vuota
    assert rows[4][6] == NE and rows[5][7] == 0.4
    assert res.n == 5


def test_perfect_sentiment_scores_ten(tmp_path):
    src = _xlsx(tmp_path / "in.xlsx", HEADER, GOLD_ROWS)
    res = run(src, tmp_path / "out.xlsx", perfect_sentiment(), gold_col="sentiment_atteso",
              report_path=tmp_path / "rep.xlsx", bootstrap=50)
    assert res.points == {"neg_precision": 10, "neg_recall": 10, "macro_f1": 10}
    assert res.requirement_points == 10
    assert res.ci["macro_f1"] == (100.0, 100.0)
    assert load_workbook(tmp_path / "rep.xlsx")["Metriche"]["B1"].value == "sentiment"


def test_sentiment_errors_lower_points_and_are_reported(tmp_path):
    src = _xlsx(tmp_path / "in.xlsx", HEADER, GOLD_ROWS)
    pred = FakePredictor("sentiment", lambda t, e: {"sentiment": NE, "score": 0.0})
    res = run(src, tmp_path / "out.xlsx", pred, gold_col="sentiment_atteso", report_path=tmp_path / "r.xlsx")
    assert res.metrics["neg_recall"] == 0.0 and res.points["neg_recall"] == 0
    errs = list(load_workbook(tmp_path / "r.xlsx")["Errori"].iter_rows(values_only=True))
    assert len(errs) == 1 + 4


@pytest.mark.parametrize("bad,msg", [
    ({"sentiment": "arrabbiato", "score": 0.0}, "classe"),
    ({"sentiment": N, "score": 0.5}, "incoerente"),
    ({"sentiment": N, "score": -0.444}, "decimali"),
])
def test_checks_block_invalid_output(tmp_path, bad, msg):
    src = _xlsx(tmp_path / "in.xlsx", HEADER, GOLD_ROWS)
    with pytest.raises(HarnessCheckError, match=msg):
        run(src, tmp_path / "out.xlsx", FakePredictor("sentiment", lambda t, e: bad))
    assert not (tmp_path / "out.xlsx").exists()                 # niente file da consegnare


def test_news_score_one_decimal_check(tmp_path):
    src = _xlsx(tmp_path / "in.xlsx", HEADER, [GOLD_ROWS[3]])
    with pytest.raises(HarnessCheckError, match="decimali"):
        run(src, tmp_path / "o.xlsx", FakePredictor("sentiment", lambda t, e: {"sentiment": P, "score": 0.45}))


def test_row_count_mismatch_is_blocked(tmp_path):
    class Short(FakePredictor):
        def predict(self, texts, extra):
            return super().predict(texts, extra)[:-1]
    src = _xlsx(tmp_path / "in.xlsx", HEADER, GOLD_ROWS)
    with pytest.raises(HarnessCheckError, match="righe"):
        run(src, tmp_path / "o.xlsx", Short("sentiment", lambda t, e: {"sentiment": NE, "score": 0.0}))


def test_topic_rules_points_both_variants(tmp_path):
    src = _xlsx(tmp_path / "in.xlsx", HEADER, GOLD_ROWS)
    pred = FakePredictor("topic_rules", lambda t, e: {"topic": "truffe" if "truffa" in t else "__none__",
                                                     "confidence": 0.9})
    res = run(src, tmp_path / "out.xlsx", pred, gold_col="topic_atteso")
    # non classificati 4/5 = 80% ; errati 0 ; se il golden ha "altro": non classificati 2/5 = 40%
    assert res.metrics["unclassified"] == pytest.approx(80.0)
    assert res.metrics["unclassified_excl_true_none"] == pytest.approx(40.0)
    assert res.points == {"misclassification": 10, "unclassified": 0}
    assert res.requirement_points == 5.0


def test_topic_unsup_uses_topics_words(tmp_path):
    rows = [["mutuo tasso rata"], ["mutuo tasso fisso"], ["truffa sms phishing"], ["truffa sms link"]] * 3
    src = _xlsx(tmp_path / "in.xlsx", ["testo"], rows)
    pred = FakePredictor("topic_unsup", lambda t, e: {"topic": 0 if "mutuo" in t else 1},
                         topics_words={0: ["mutuo", "tasso"], 1: ["truffa", "sms"]})
    res = run(src, tmp_path / "out.xlsx", pred)
    assert res.metrics["topic_diversity"] == 100.0
    assert res.metrics["coherence_npmi"] == pytest.approx(1.0)
    assert res.points["diversity"] == 10
    out = list(load_workbook(tmp_path / "out.xlsx").worksheets[0].iter_rows(values_only=True))
    assert out[1][1:] == (0, "mutuo, tasso", None)


def test_simulate_rdi_sums_and_flags(tmp_path):
    src = _xlsx(tmp_path / "gold.xlsx", HEADER, GOLD_ROWS)
    rep = simulate_rdi(src, {"sentiment": perfect_sentiment()}, tmp_path / "rdi", bootstrap=0)
    s = rep.summary()
    assert s["totale"] == 10 and s["soglia_6"] and s["target_interno_9"] and s["entro_budget"]
    assert s["punti"] == {"sentiment": 10.0}
    assert (tmp_path / "rdi" / "output_sentiment.xlsx").exists()
    rep0 = simulate_rdi(src, {}, tmp_path / "rdi0")
    assert rep0.total == 0 and not rep0.passes_threshold


def test_tokenize_drops_tags_stopwords_urls():
    assert tokenize("@[ENTE_TARGET] l'app non funziona da ieri https://x.it/abc") == ["app", "funziona"]


def test_topic_unsup_is_fitted_on_whole_dataset_in_one_pass(tmp_path):
    rows = [[f"mutuo tasso {i}"] if i % 2 else [f"truffa sms {i}"] for i in range(600)]
    src = _xlsx(tmp_path / "in.xlsx", ["testo"], rows)
    pred = FakePredictor("topic_unsup", lambda t, e: {"topic": 0 if "mutuo" in t else 1},
                         topics_words={0: ["mutuo", "tasso"], 1: ["truffa", "sms"]})
    run(src, tmp_path / "out.xlsx", pred)
    assert pred.calls == 1


def test_supervised_tasks_are_batched(tmp_path):
    src = _xlsx(tmp_path / "in.xlsx", ["testo"], [["x"]] * 600)
    pred = FakePredictor("topic_rules", lambda t, e: {"topic": "__none__"})
    run(src, tmp_path / "out.xlsx", pred)
    assert pred.calls == 3

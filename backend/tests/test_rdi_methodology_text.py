"""Testo della metodologia (§6.4): niente affermazioni non vere nel documento da firmare."""
from app.reptech.core.rdi import methodology as M

TASKS = {"sentiment": {"label": "Task 1 — sentiment", "criterion": "margine", "found": 3, "reviewed": 0,
                       "corrected": 0, "others": 0}}


def test_corrected_version_without_review_does_not_claim_a_human_review():
    txt = M.review_section({"version": "corrected", "tasks": TASKS, "rows": []})
    assert "nessun caso è stato rivisto" in txt
    assert "una persona ha rivisto" not in txt
    assert "Registro delle correzioni" not in txt


def test_corrected_version_with_review_keeps_the_review_text():
    tasks = {"sentiment": {**TASKS["sentiment"], "reviewed": 2, "corrected": 1}}
    row = {"task_label": "Task 1", "post_id": "7", "model_label": "neutro", "value_label": "negativo"}
    txt = M.review_section({"version": "corrected", "tasks": tasks, "rows": [row]})
    assert "una persona ha rivisto" in txt and "Registro delle correzioni" in txt


def test_embedding_is_described_where_it_really_runs():
    azure = M._embedding_text("azure/text-embedding-3-large")
    assert "Azure AI Foundry" in azure and "sentence-transformers" not in azure
    assert "sentence-transformers" in M._embedding_text("intfloat/multilingual-e5-large")
    assert "solo TF-IDF" in M._embedding_text(None)


def test_alternatives_table_shows_llm_parameters_so_rows_are_distinguishable():
    rows = [{"motore": "locale:tfidf+logreg", "punti_cv": 10.0, "feature": "tfidf", "C": 1.0},
            {"motore": "llm+locale:azure/x", "punti_cv": 10.0, "soglia_locale": 0.6},
            {"motore": "llm+locale:azure/x", "punti_cv": 10.0, "soglia_locale": 0.7}]
    table = M._table(rows)
    assert "soglia_locale" in table.splitlines()[0]
    body = table.splitlines()[2:]
    assert len(set(body)) == len(body)


def test_reproducibility_names_the_llm_and_is_honest_about_it():
    cfg = {"embedding_model": "azure/text-embedding-3-large", "llm_model": "azure/gpt-6-sol",
           "sentiment_engine": "auto", "topic_engine": "auto", "unclassified_mode": "gold_positive", "seed": 42}
    cmd = M._repro_command(cfg)
    assert "--llm-model azure/gpt-6-sol" in cmd and "--seed 42" in cmd
    assert "può cambiare" in M._repro_note(cfg)
    local = {**cfg, "embedding_model": "intfloat/multilingual-e5-large", "llm_model": ""}
    assert "--llm-model" not in M._repro_command(local) and "stessi risultati" in M._repro_note(local)

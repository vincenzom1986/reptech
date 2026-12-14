"""Analisi del tono (RF-SOCIAL-QUAL-001): regole, LLM verificato, affinamento, pipeline, validazione."""
import io
from datetime import datetime, timezone

import pytest
from openpyxl import Workbook, load_workbook

from app.models import MentionEnrichment, MentionPrediction
from app.reptech import monitor as mon
from app.reptech.classifier import FakeReptechClassifier, apply_tone, run_classification
from app.reptech.core import tone as tn
from app.reptech.core.llm_labeler import Label, LabelItem, PROMPT_VERSION, parse_response
from app.reptech.enrich import run_entities
from tests.reptech_helpers import ENTI, TEMATICO, add, make_project, upload

U = timezone.utc


# --- regole ---------------------------------------------------------------------------------

@pytest.mark.parametrize("tid", tn.TONE_IDS)
def test_guideline_examples_are_recognised(tid):
    """Gli esempi delle linee guida (annotatori e prompt) sono riconosciuti dalle regole."""
    for e in tn.TONES[tid]["esempi"]:
        assert tn.detect_tone(e).tone == tid, e


def test_sarcasm_needs_negative_context():
    assert tn.detect_tone("Complimenti per la nuova app, bellissima").tone == "apprezzamento"
    r = tn.detect_tone("Complimenti [ENTE_TARGET], ancora bloccato il conto")
    assert r.tone == "sarcasmo" and "Complimenti" in r.evidence


def test_evidence_and_confidence():
    r = tn.detect_tone("VERGOGNA!!! Siete dei LADRI")
    assert r.tone == "rabbia" and r.confidence >= 0.85 and "VERGOGNA" in r.evidence
    mixed = tn.detect_tone("Buongiorno, come posso fare? Sono preoccupato per i miei risparmi")
    assert mixed.confidence < r.confidence                          # due toni in gara → meno sicuro
    assert tn.detect_tone("[ENTE_TARGET] ha aggiornato l'app").confidence == 0.5
    assert "ENTE_TARGET" not in " ".join(tn.detect_tone("[ENTE_TARGET] [ENTE_ALTRO] ok").evidence)   # le maschere non sono "maiuscole"


def test_normalize_tone():
    assert tn.normalize_tone("Rabbia") == "rabbia"
    assert tn.normalize_tone("Sarcasmo / ironia") == "sarcasmo" and tn.normalize_tone("ironia") == "sarcasmo"
    assert tn.normalize_tone("felicità") is None and tn.normalize_tone(None) is None


def test_llm_tone_quote_is_verified():
    ok = tn.from_llm("frustrazione", "nessuno risponde", 0.8, "Da giorni nessuno   RISPONDE", "llm:x@v2")
    assert (ok.tone, ok.confidence, ok.evidence) == ("frustrazione", 0.8, ("nessuno risponde",))
    bad = tn.from_llm("rabbia", "frase inventata", 0.9, "testo diverso", "llm:x@v2")
    assert bad.confidence == 0.45 and bad.evidence == ()           # citazione non trovata: scartata e confidenza dimezzata
    assert tn.from_llm("boh", "x", 1, "x", "v") is None


def test_refine_sentiment_rules():
    sarc = tn.ToneResult("sarcasmo", 0.9)
    assert tn.refine_sentiment("positivo", sarc)[0] == "negativo"
    assert tn.refine_sentiment("neutro", sarc)[0] == "negativo"                     # ironia su testo "neutro"
    assert tn.refine_sentiment("neutro", tn.ToneResult("sarcasmo", 0.5)) == ("neutro", None)   # incerto: invariato
    assert tn.refine_sentiment("negativo", tn.ToneResult("rabbia", 0.8))[0] == "fortemente negativo"
    assert tn.refine_sentiment("negativo", tn.ToneResult("rabbia", 0.5)) == ("negativo", None)   # sotto soglia
    assert tn.refine_sentiment("negativo", tn.ToneResult("frustrazione", 0.9)) == ("negativo", None)


# --- LLM: prompt e parser -------------------------------------------------------------------

def test_parse_response_reads_tone_only_for_posts():
    batch = [LabelItem("1", "post", "x"), LabelItem("2", "news", "y"), LabelItem("3", "post", "z")]
    out = ('[{"i":1,"sentiment":"negativo","topics":[],"interlocution":true,"tone":"Frustrazione",'
           '"tone_evidence":"x","tone_confidence":0.7},'
           '{"i":2,"sentiment":"neutro","topics":[],"interlocution":null,"tone":"rabbia"},'
           '{"i":3,"sentiment":"neutro","topics":[],"interlocution":false,"tone":"inventato"}]')
    a, b, c = parse_response(out, batch, [], "llm:x")
    assert (a.tone, a.tone_evidence, a.tone_confidence, a.prompt_version) == ("frustrazione", "x", 0.7, PROMPT_VERSION)
    assert b.tone is None and c.tone is None and c.sentiment == "neutro"      # tono non valido: il resto regge


# --- pipeline -------------------------------------------------------------------------------

@pytest.fixture
def seeded(db, db_org_id):
    pid, ds = make_project(db, db_org_id)
    upload(db, pid, ENTI)
    upload(db, pid, TEMATICO, kind="tematico")
    ids = {
        "sarc": add(db, pid, ds, "Complimenti @bancaxyz, conto bloccato da giorni. Bravissimi", author="a",
                    at=datetime(2026, 5, 4, 9, tzinfo=U)),
        "rage": add(db, pid, ds, "VERGOGNA @bancaxyz, siete dei ladri", author="b", at=datetime(2026, 5, 4, 10, tzinfo=U)),
        "ask": add(db, pid, ds, "@bancaxyz come posso sbloccare la carta?", author="c", at=datetime(2026, 5, 4, 11, tzinfo=U)),
        "news": add(db, pid, ds, "Banca XYZ multata, vergogna", author="Sole", channel="News", title="XYZ",
                    at=datetime(2026, 5, 4, 12, tzinfo=U)),
    }
    run_entities(db, pid)
    return pid, ids


def _fake(it):
    t = it.text_masked.lower()
    if "complimenti" in t:
        return ("positivo", (), False)          # il modello "cade" nell'ironia
    if "ladri" in t or "multata" in t:
        return ("negativo", (), True)
    return ("neutro", (), True)


def test_pipeline_stores_tone_and_refines_sentiment(db, seeded):
    pid, ids = seeded
    run_classification(db, pid, FakeReptechClassifier(_fake))
    e = {k: db.get(MentionEnrichment, v) for k, v in ids.items()}
    assert (e["sarc"].tone, e["sarc"].sentiment_class, e["sarc"].sentiment_refined_from) == ("sarcasmo", "negativo", "positivo")
    assert "affinato dal tono" in e["sarc"].sentiment_rationale and e["sarc"].sentiment_score < 0
    assert (e["rage"].tone, e["rage"].sentiment_class, e["rage"].sentiment_refined_from) == ("rabbia", "fortemente negativo", "negativo")
    assert (e["ask"].tone, e["ask"].sentiment_refined_from) == ("richiesta", None)
    assert e["ask"].tone_source == tn.RULES_VERSION and e["ask"].tone_evidence and e["ask"].tone_confidence > 0.5
    assert e["news"].tone is None and e["news"].sentiment_class == "negativo"      # articoli: niente tono
    p = db.query(MentionPrediction).filter_by(mention_id=ids["sarc"]).one()          # registro coerente
    assert (p.tone, p.sentiment_class, p.sentiment_refined_from) == ("sarcasmo", "negativo", "positivo")


class _LlmToneClassifier(FakeReptechClassifier):
    def classify(self, items, topics, *, db=None, org_id=None):
        return [Label(it.uid, self.version, PROMPT_VERSION, "negativo", "ok", (), True,
                      tone="frustrazione", tone_evidence="bloccato da giorni", tone_confidence=0.8)
                if it.source_type == "post" else Label(it.uid, self.version, PROMPT_VERSION, "neutro", None, (), None)
                for it in items]


def test_pipeline_prefers_verified_llm_tone(db, seeded):
    pid, ids = seeded
    run_classification(db, pid, _LlmToneClassifier(version="llm:x@v2"))
    s = db.get(MentionEnrichment, ids["sarc"])
    assert (s.tone, s.tone_evidence, s.tone_source) == ("frustrazione", ["bloccato da giorni"], "llm:llm:x@v2")
    r = db.get(MentionEnrichment, ids["rage"])            # citazione assente nel testo → confidenza dimezzata
    assert r.tone == "frustrazione" and r.tone_confidence == 0.4 and r.tone_evidence == []


def test_apply_tone_backfills_and_recomputes_history(db, seeded, monkeypatch):
    pid, ids = seeded
    run_classification(db, pid, FakeReptechClassifier(_fake))
    assert apply_tone(db, pid) == 0                          # già calcolato: nessun cambio
    from app.models import MentionEntity
    # storico senza tono: sul contenuto e sulla sua coppia (la migrazione copia l'uno sull'altra, D4)
    for e in [*db.query(MentionEnrichment).filter_by(project_id=pid), *db.query(MentionEntity).filter_by(project_id=pid)]:
        e.tone = e.tone_source = e.tone_confidence = e.tone_evidence = None
        if e.sentiment_refined_from:
            e.sentiment_class, e.sentiment_refined_from = e.sentiment_refined_from, None
    db.commit()
    assert apply_tone(db, pid) == 3                          # i 3 post degli utenti, non l'articolo
    s = db.get(MentionEnrichment, ids["sarc"])
    assert (s.tone, s.sentiment_class, s.sentiment_refined_from) == ("sarcasmo", "negativo", "positivo")
    assert s.sentiment_rationale.count("affinato dal tono") == 1
    assert apply_tone(db, pid) == 0                          # idempotente, motivazione non duplicata
    # una regola cambiata si applica allo storico ripartendo dal sentiment ORIGINALE del modello
    monkeypatch.setattr(tn, "refine_sentiment", lambda sent, tone: (sent, None))
    assert apply_tone(db, pid) == 2                          # sarcasmo e rabbia tornano all'originale
    s = db.get(MentionEnrichment, ids["sarc"])
    assert (s.sentiment_class, s.sentiment_refined_from) == ("positivo", None) and "affinato" not in (s.sentiment_rationale or "")


def test_apply_tone_keeps_llm_tone(db, seeded):
    pid, ids = seeded
    run_classification(db, pid, _LlmToneClassifier(version="llm:x@v2"))
    assert apply_tone(db, pid) == 0
    assert db.get(MentionEnrichment, ids["sarc"]).tone == "frustrazione"          # non sovrascritto dalle regole


# --- validazione ----------------------------------------------------------------------------

def test_evaluate_tone_metrics_and_calibration():
    gold = ["rabbia", "rabbia", "richiesta", "sarcasmo", None]
    pred = ["rabbia", "frustrazione", "richiesta", "apprezzamento", "rabbia"]
    conf = [0.9, 0.55, 0.8, 0.3, 0.9]
    m = tn.evaluate_tone(gold, pred, conf)
    assert m["n"] == 4 and m["accuracy"] == 50.0
    per = {x["tone"]: x for x in m["per_tone"]}
    assert (per["rabbia"]["precision"], per["rabbia"]["recall"]) == (100.0, 50.0)
    assert {(b["from"], b["n"], b["accuracy"]) for b in m["calibration"]} == {
        (0.0, 1, 0.0), (0.5, 1, 0.0), (0.7, 1, 100.0), (0.85, 1, 100.0)}
    assert tn.evaluate_tone([None], ["rabbia"]) == {}


def _xlsx(rows) -> bytes:
    wb = Workbook()
    ws = wb.active
    for r in rows:
        ws.append(list(r))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_evaluate_workbook_reports_tone_and_refinement(db, seeded):
    pid, _ = seeded
    content = _xlsx([("testo", "sentiment", "tono"),
                     ("Complimenti @bancaxyz, conto bloccato da giorni. Bravissimi", "negativo", "sarcasmo"),
                     ("@bancaxyz come posso sbloccare la carta?", "neutro", "richiesta"),
                     ("@bancaxyz è la terza volta che scrivo, nessuno risponde", "negativo", "frustrazione")])
    data, summary = mon.evaluate_workbook(db, pid, content, FakeReptechClassifier(_fake))
    assert summary["tone"]["accuracy"] == 100.0 and summary["tone"]["n"] == 3
    ref = summary["tone_refinement"]
    assert ref["changed"] == 1 and ref["delta_macro_f1"] > 0              # il tono corregge l'ironia
    wb = load_workbook(io.BytesIO(data))
    labels = [r[0] for r in wb["Metriche"].iter_rows(values_only=True) if r]
    assert "contributo del tono al sentiment" in labels and "tono" in labels
    with pytest.raises(mon.InputError, match="tono"):
        mon.evaluate_workbook(db, pid, _xlsx([("testo", "tono"), ("x", "felicissimo")]), FakeReptechClassifier(_fake))


def test_playground_tone_analysis_explains(db, seeded):
    pid, _ = seeded
    [r] = mon.analyze(db, pid, [{"text": "@bancaxyz ho paura di aver perso i miei risparmi"}],
                      FakeReptechClassifier(_fake), analysis="tone")
    assert r["tone"] == "preoccupazione" and r["tone_label"] == "Preoccupazione / ansia"
    assert r["tone_confidence"] > 0.5 and "i miei risparmi" in r["tone_evidence"]
    assert "sentiment_class" not in r and "[ENTE_TARGET]" in r["masked_text"]


def test_methodology_doc_covers_taxonomy():
    from pathlib import Path
    doc = (Path(__file__).resolve().parents[2] / "docs" / "reptech" / "tono-metodologia.md").read_text(encoding="utf-8")
    for tid, d in tn.TONES.items():
        assert f"`{tid}`" in doc and d["label"] in doc, tid
    assert tn.RULES_VERSION in doc and str(tn.REFINE_MIN_CONFIDENCE).replace(".", ",") in doc


def test_social_tone_breakdown():
    from types import SimpleNamespace as N
    from app.reptech.analytics import tone_breakdown
    rows = [N(tone="rabbia", sentiment_score=-1.0, sentiment_class="fortemente negativo"),
            N(tone="rabbia", sentiment_score=-0.5, sentiment_class="negativo"),
            N(tone="neutro", sentiment_score=0.0, sentiment_class="neutro"),
            N(tone="richiesta", sentiment_score=0.0, sentiment_class="neutro"), N(tone=None)]
    out = tone_breakdown(rows)
    assert [t["tone"] for t in out] == ["rabbia", "richiesta", "neutro"]          # neutro in fondo
    assert (out[0]["count"], out[0]["pct"], out[0]["avg_score"], out[0]["negative_pct"]) == (2, 50.0, -0.75, 100.0)


def test_apply_tone_per_pair_copies_only_principal(db, db_org_id, monkeypatch):
    """Tono per coppia (I4): ogni coppia usa il testo mascherato verso il proprio ente; il contenuto
    prende solo quello della coppia principale (D2)."""
    from app.models import MentionEntity
    pid, ds = make_project(db, db_org_id)
    upload(db, pid, ENTI)
    m = add(db, pid, ds, "@bancaxyz ottima, @banca_abc non funziona")          # principale: xyz
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(lambda it: ("negativo", (), True)))
    seen = []

    def regole(text):
        seen.append(text)
        if "[ENTE_TARGET] non funziona" in (text or ""):
            return tn.ToneResult("rabbia", 0.9, ("non funziona",), tn.RULES_VERSION)
        return tn.ToneResult("neutro", 0.5, (), tn.RULES_VERSION)
    monkeypatch.setattr(tn, "detect_tone", regole)
    assert apply_tone(db, pid) == 2
    assert sorted(seen) == ["@[ENTE_ALTRO] ottima, @[ENTE_TARGET] non funziona",
                            "@[ENTE_TARGET] ottima, @[ENTE_ALTRO] non funziona"]
    db.expire_all()
    pairs = {p.entity_key: p for p in db.query(MentionEntity).filter_by(mention_id=m)}
    e = db.get(MentionEnrichment, m)
    assert (pairs["abc"].tone, pairs["abc"].sentiment_class, pairs["abc"].sentiment_refined_from) == (
        "rabbia", "fortemente negativo", "negativo")
    assert (pairs["xyz"].tone, pairs["xyz"].sentiment_class) == ("neutro", "negativo")
    assert (e.tone, e.sentiment_class, e.sentiment_refined_from) == ("neutro", "negativo", None)

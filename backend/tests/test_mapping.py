from app.ingest.ai.mapping_suggest import FakeMappingSuggester
from app.ingest.mapping import propose_mapping


def _by_col(proposals):
    return {p.column: p for p in proposals}


def test_heuristic_exact_alias_match():
    props = _by_col(propose_mapping(["Author", "Message", "Likes"], []))
    assert props["Author"].canonical_field == "author_handle"
    assert props["Author"].source == "heuristic"
    assert props["Message"].canonical_field == "text"
    assert props["Likes"].canonical_field == "likes"


def test_template_takes_priority():
    template = {"Autore": "author_handle"}
    props = _by_col(propose_mapping(["Autore"], [], template=template))
    assert props["Autore"].canonical_field == "author_handle"
    assert props["Autore"].source == "template"
    assert props["Autore"].confidence == 1.0


def test_ai_fallback_for_unresolved_columns():
    suggester = FakeMappingSuggester({"Xyz": "text"})
    props = _by_col(propose_mapping(["Xyz"], [{"Xyz": "ciao"}], suggester=suggester))
    assert props["Xyz"].canonical_field == "text"
    assert props["Xyz"].source == "ai"


def test_unmapped_when_no_match_and_no_suggester():
    props = _by_col(propose_mapping(["Zzz"], []))
    assert props["Zzz"].canonical_field is None
    assert props["Zzz"].source == "unmapped"


def test_heuristic_maps_brandwatch_camelcase_columns():
    # Real Brandwatch "Conversation Stream" export column names (camelCase + compound),
    # which the heuristic previously failed to map -> author/date/followers/id stayed empty.
    headers = [
        "UniversalMessageId", "SocialNetwork", "SenderScreenName", "Sender Followers Count",
        "Message", "CreatedTime", "Language", "CountryCode", "MediaTypeList", "Permalink",
        "Retweets", "Favorites", "Sentiment",
    ]
    props = _by_col(propose_mapping(headers, []))
    assert props["SenderScreenName"].canonical_field == "author_handle"
    assert props["CreatedTime"].canonical_field == "published_at"
    assert props["Sender Followers Count"].canonical_field == "author_followers"
    assert props["UniversalMessageId"].canonical_field == "external_id"
    assert props["CountryCode"].canonical_field == "country"
    assert props["MediaTypeList"].canonical_field == "media_type"
    # already-working ones must keep mapping
    assert props["Message"].canonical_field == "text"
    assert props["Sentiment"].canonical_field == "sentiment"
    assert props["Permalink"].canonical_field == "url"
    assert props["Retweets"].canonical_field == "shares"
    assert props["Favorites"].canonical_field == "likes"


def test_heuristic_maps_brandwatch_mention_export_title_case():
    # Real Brandwatch "Mention Data Export" (Title Case) column names.
    # Prima del fix "Page Type" non era riconosciuto -> il canale restava vuoto
    # e il file finiva in "da rivedere". Deve mappare a channel.
    # One-column-per-field: la candidata text piu' "magra" (Snippet) viene
    # declassata a favore di Full Text (design approvato 2026-07-03).
    headers = [
        "Query Id", "Query Name", "Date", "Title", "Snippet", "Full Text", "Url",
        "Domain", "Sentiment", "Emotion", "Page Type", "Language", "Country Code",
        "Author", "Avatar", "Checked",
    ]
    sample = [
        {"Snippet": "Inaugurata oggi", "Full Text": "Inaugurata oggi, alla presenza del direttore, la nuova sede dell'agenzia"},
        {"Snippet": "", "Full Text": "Un secondo testo completo e lungo del post originale"},
    ]
    props = _by_col(propose_mapping(headers, sample))
    assert props["Page Type"].canonical_field == "channel"
    assert props["Page Type"].source == "heuristic"
    assert props["Page Type"].confidence == 1.0
    # gli altri campi chiave restano mappati come prima
    assert props["Date"].canonical_field == "published_at"
    assert props["Full Text"].canonical_field == "text"
    assert props["Snippet"].canonical_field is None
    assert props["Snippet"].source == "demoted"
    assert props["Snippet"].demoted_for == "text"
    assert props["Sentiment"].canonical_field == "sentiment"
    assert props["Author"].canonical_field == "author_handle"


def test_page_type_alias_does_not_swallow_neighbors():
    # Guardia anti-regressione: "page type" NON deve fare falso-positivo fuzzy
    # su colonne vicine. "Media Type" resta media_type; "Post Type" non finisce su channel.
    props = _by_col(propose_mapping(["Media Type", "Post Type"], []))
    assert props["Media Type"].canonical_field == "media_type"
    assert props["Post Type"].canonical_field is None


# ---------------------------------------------------------------------------
# Guardia fuzzy su alias corti
# ---------------------------------------------------------------------------

def test_fuzzy_guard_short_aliases_only_exact():
    # "poste" ~ alias "post" (fuzz 88.9 >= 88) NON deve più agganciare text via fuzzy
    props = _by_col(propose_mapping(["poste"], []))
    assert props["poste"].canonical_field is None
    # gli alias corti restano validi per match ESATTO...
    props = _by_col(propose_mapping(["Post", "Url"], []))
    assert props["Post"].canonical_field == "text"
    assert props["Url"].canonical_field == "url"
    # ...e i match lunghi (esatti e fuzzy) non cambiano
    # (chiamate separate: con one-column-per-field due colonne channel nello
    # stesso file non coesistono piu' — adjudicazione controller 2026-07-03)
    props = _by_col(propose_mapping(["Page Type"], []))
    assert props["Page Type"].canonical_field == "channel"
    props = _by_col(propose_mapping(["PageType"], []))
    assert props["PageType"].canonical_field == "channel"


# ---------------------------------------------------------------------------
# Best-column: una sola colonna per campo
# ---------------------------------------------------------------------------

def test_best_column_by_coverage_demotes_losers():
    # Full Text pieno 3/3, Snippet 1/3: entrambe alias esatti di text -> vince Full Text
    sample = [
        {"Full Text": "testo lungo e completo", "Snippet": "breve"},
        {"Full Text": "altro testo pieno", "Snippet": ""},
        {"Full Text": "terzo testo", "Snippet": None},
    ]
    props = _by_col(propose_mapping(["Snippet", "Full Text"], sample))
    assert props["Full Text"].canonical_field == "text"
    assert props["Snippet"].canonical_field is None
    assert props["Snippet"].source == "demoted"
    assert props["Snippet"].demoted_for == "text"
    assert props["Snippet"].confidence == 0.0


def test_best_column_tie_coverage_wins_avg_length():
    # copertura pari (2/2) -> vince la lunghezza media dei valori
    sample = [
        {"Snippet": "corto", "Full Text": "molto molto piu' lungo del piccolo snippet"},
        {"Snippet": "breve", "Full Text": "ancora un testo lungo e articolato davvero"},
    ]
    props = _by_col(propose_mapping(["Snippet", "Full Text"], sample))
    assert props["Full Text"].canonical_field == "text"
    assert props["Snippet"].source == "demoted"


def test_template_choice_never_demoted():
    # il template (scelta umana) vince anche su una candidata automatica piu' "piena"
    sample = [{"Colonna X": "", "Full Text": "pieno"}]
    props = _by_col(propose_mapping(
        ["Colonna X", "Full Text"], sample, template={"Colonna X": "text"},
    ))
    assert props["Colonna X"].canonical_field == "text"
    assert props["Colonna X"].source == "template"
    assert props["Full Text"].canonical_field is None
    assert props["Full Text"].source == "demoted"
    assert props["Full Text"].demoted_for == "text"


def test_single_candidate_untouched():
    props = _by_col(propose_mapping(["Full Text"], []))
    assert props["Full Text"].canonical_field == "text"
    assert props["Full Text"].source == "heuristic"


def test_demotion_exemption_survives_empty_sample_column():
    """PIN — NON "aggiustare" questo comportamento: sembra un difetto, e' una feature.

    `_demote_duplicate_candidates` calcola `min_cov = min(len(m) for m in masks)`:
    con una colonna VUOTA nel sample min_cov=0 -> threshold=0 -> la maschera vuota
    non interseca nulla -> complementary=True -> nessuna demotion. Il follow-up I-2
    lo chiamava "esenzione banalmente vera" e proponeva di chiedere `min_cov > 0`.

    Ma e' esattamente il caso LinkedIn reale: `commentary` e' vuota nelle prime 5
    righe (il sample) perche' i commenti stanno in FONDO al file, e solo grazie a
    questa esenzione il multi-mapping sopravvive preservando il testo dei commenti.
    Chiedere `min_cov > 0` declasserebbe `commentary` = PERDITA DI DATI (il merge
    lo fa poi lo skip-empty-overwrite di `normalize_dataframe`).
    Vedi docs/superpowers/specs/2026-07-15-debito-export-design.md §6.
    """
    # "content" e "commentary" sono entrambe alias esatti di text; nel sample
    # (= le prime righe del file, tutti post) commentary e' vuota.
    sample = [
        {"content": "post pubblicato da un profilo", "commentary": ""},
        {"content": "altro post con testo pieno", "commentary": None},
        {"content": "terzo post", "commentary": "   "},
    ]
    props = _by_col(propose_mapping(["content", "commentary"], sample))
    assert props["content"].canonical_field == "text"
    assert props["commentary"].canonical_field == "text"   # NON declassata
    assert props["content"].demoted_for is None
    assert props["commentary"].demoted_for is None
    assert props["commentary"].source != "demoted"


# ---------------------------------------------------------------------------
# Gate AI: template -> mai; campi chiave coperti -> mai; cap 40
# ---------------------------------------------------------------------------

class _CountingSuggester(FakeMappingSuggester):
    def __init__(self, mapping):
        super().__init__(mapping)
        self.calls = 0
        self.last_unresolved: list[str] | None = None

    def suggest(self, headers, sample_rows, unresolved, db=None, org_id=None):
        self.calls += 1
        self.last_unresolved = list(unresolved)
        return super().suggest(headers, sample_rows, unresolved, db=db, org_id=org_id)


def test_ai_skipped_when_template_exists():
    s = _CountingSuggester({"Xyz": "text"})
    props = _by_col(propose_mapping(["Xyz"], [], template={"Altro": "text"}, suggester=s))
    assert s.calls == 0
    assert props["Xyz"].canonical_field is None   # resta unmapped, niente AI


def test_ai_skipped_when_key_fields_covered():
    s = _CountingSuggester({"Boh": "reach"})
    headers = ["Date", "Full Text", "Page Type", "Author", "Sentiment", "Boh"]
    props = _by_col(propose_mapping(headers, [], suggester=s))
    assert s.calls == 0
    assert props["Boh"].canonical_field is None


def test_ai_called_when_key_field_missing_and_capped_at_40():
    # manca published_at -> l'AI parte, ma con al massimo 40 colonne non risolte
    s = _CountingSuggester({})
    headers = ["Full Text", "Page Type", "Author", "Sentiment"] + [f"Col{i}" for i in range(60)]
    propose_mapping(headers, [], suggester=s)
    assert s.calls == 1
    assert s.last_unresolved is not None and len(s.last_unresolved) <= 40

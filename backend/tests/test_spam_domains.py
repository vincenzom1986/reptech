from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.api.analytics import _fetch_rows
from app.metrics.brands import brand_comparison
from app.metrics.indices import DEFAULT_INDEX_CONFIG
from app.metrics.insights import domain_breakdown, is_noise_post, is_spam_domain
from app.metrics.sql_summary import sql_summary
from app.models import Mention, Project


def test_is_spam_domain():
    spam = [
        "casino-non-aams52789.pointblog.net", "livecom00098.onesmablog.com",
        "gewara.v103830.goserver.host", "siti-non-aams74718.pointblog.net",
        "slot-gacor.example.id", "shop-viagra.net", "best-pharma-online.com",
    ]
    for d in spam:
        assert is_spam_domain(d) is True, d
    legit = [
        "fcinter1908.it", "assopoker.com", "jamma.it", "agimeg.it", "twitter.com", "sport.it",
        "grm-5046.rostiapp.cz", "mininterno.net", "", None, "betterhomes.com", "alphabet.com",
    ]
    for d in legit:
        assert is_spam_domain(d) is False, d


def test_is_noise_post_uses_domain_handle_and_text():
    assert is_noise_post({"domain": "x00098.onesmablog.com", "author_handle": "Mario", "text": "ok"}) is True
    assert is_noise_post({"domain": "sport.it", "author_handle": "admin", "text": "ok"}) is True
    assert is_noise_post({"domain": "equip.gtmarine.ru", "author_handle": "Mario",
                          "text": "Betway offre ai casino non AAMS un bonus"}) is True
    assert is_noise_post({"domain": "jamma.it", "author_handle": "Redazione Jamma",
                          "text": "ADM pubblica i dati del gioco"}) is True  # firma generica
    assert is_noise_post({"domain": "jamma.it", "author_handle": "Lorenzo Zoppi",
                          "text": "ADM pubblica i dati del gioco"}) is False
    # il lessico del gioco legale non è un indizio di spam
    assert is_noise_post({"domain": "sport.it", "author_handle": "Lorenzo Zoppi",
                          "text": "Betway lancia un bonus di benvenuto autorizzato ADM"}) is False


def _m(pid, **kw):
    base = dict(project_id=pid, sentiment=0.0, reach=1, published_at=datetime(2026, 5, 1, tzinfo=timezone.utc))
    base.update(kw)
    return Mention(**base)


def _seed(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="P", org_id=db_org_id)
        s.add(p)
        s.flush()
        s.add_all([
            _m(p.id, domain="casino-non-aams52789.pointblog.net", author_handle="pointblog.net RSS feed", text="casino"),
            _m(p.id, domain="casino-non-aams52789.pointblog.net", author_handle="pointblog.net RSS feed", text="casino"),
            _m(p.id, domain="casino-non-aams52789.pointblog.net", author_handle="pointblog.net RSS feed", text="casino"),
            _m(p.id, domain="jamma.it", author_handle="Lorenzo Zoppi", text="ADM: nuove regole per il gioco"),
            _m(p.id, domain="jamma.it", author_handle="admin", text="ADM e i concessionari"),
            _m(p.id, domain=" twitter.com ", author_handle="mario", text="ADM ok"),
            # splog firmato SOLO da account CMS predefiniti: escluso dalla classifica domini
            _m(p.id, domain="equip.gtmarine.ru", author_handle="admin", text="bonus casino"),
            _m(p.id, domain="equip.gtmarine.ru", author_handle="Admin", text="bonus casino"),
            _m(p.id, domain="equip.gtmarine.ru", author_handle="root", text="bonus casino"),
            _m(p.id, domain="equip.gtmarine.ru", author_handle="admin2", text="bonus casino"),
        ])
        s.commit()
        return p.id


def test_spam_domains_excluded_with_parity(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    db = sessionmaker(bind=db_engine)()
    rows = _fetch_rows(db, pid, None, None, None)
    got = sql_summary(db, pid, None, None, None, DEFAULT_INDEX_CONFIG)
    assert got["domain_breakdown"] == domain_breakdown(rows, top_n=25)
    # jamma.it resta (un solo post su due firmato "admin"); gtmarine e lo splog spariscono
    assert got["domain_breakdown"] == [{"domain": "jamma.it", "volume": 2}, {"domain": "twitter.com", "volume": 1}]
    db.close()


def test_brand_examples_prefer_clean_posts():
    rows = [
        {"text": "Coscia tatuata #adm #figa", "sentiment": 1.0, "reach": 500, "domain": "instagram.com",
         "author_handle": "Instagram User"},
        {"text": "Bonus casino non AAMS con ADM", "sentiment": 1.0, "reach": 900, "domain": "equip.gtmarine.ru",
         "author_handle": "admin"},
        {"text": "ADM presenta il bilancio: risultati ottimi", "sentiment": 0.8, "reach": 50, "domain": "agimeg.it",
         "author_handle": "Lorenzo Zoppi"},
        {"text": "ADM pessima gestione", "sentiment": -0.9, "reach": 10, "domain": "agimeg.it",
         "author_handle": "Lorenzo Zoppi"},
    ]
    out = brand_comparison(rows, [{"name": "ADM", "keywords": ["ADM"]}])
    assert out[0]["examples"]["positive"].startswith("ADM presenta il bilancio")
    assert out[0]["examples"]["negative"].startswith("ADM pessima")
    # senza alternative pulite si ripiega sul migliore disponibile, non su None
    only_noise = brand_comparison(rows[:1], [{"name": "ADM", "keywords": ["ADM"]}])
    assert only_noise[0]["examples"]["positive"] is not None

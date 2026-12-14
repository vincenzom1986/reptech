from alembic.config import Config
from alembic.script import ScriptDirectory


def test_single_head_revision():
    cfg = Config("alembic.ini")
    script = ScriptDirectory.from_config(cfg)
    heads = script.get_heads()
    assert len(heads) == 1, f"Expected exactly one migration head, got {heads}"


def _migrazione(nome):
    import importlib.util
    from pathlib import Path
    path = next(Path("alembic/versions").glob(f"{nome}_*.py"))
    spec = importlib.util.spec_from_file_location(path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_language_origin_migration_marks_existing_languages_as_source():
    """Salita e discesa su un database in memoria con le sole colonne che la migrazione tocca."""
    import sqlalchemy as sa
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    mod = _migrazione("b4c5d6e7f8a9")
    assert mod.down_revision == "a3b4c5d6e7f8"
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(sa.text("CREATE TABLE mentions (id INTEGER PRIMARY KEY, language TEXT)"))
        conn.execute(sa.text("CREATE TABLE mention_enrichment (mention_id INTEGER PRIMARY KEY)"))
        conn.execute(sa.text("INSERT INTO mentions (id, language) VALUES (1, 'it'), (2, NULL), (3, ''), (4, 'en')"))
        conn.execute(sa.text("INSERT INTO mention_enrichment (mention_id) VALUES (1), (2), (3)"))   # la 4 non è arricchita
        with Operations.context(MigrationContext.configure(conn)):
            mod.upgrade()
        rows = dict(conn.execute(sa.text("SELECT mention_id, language_origin FROM mention_enrichment")).all())
        assert rows == {1: "fonte", 2: None, 3: None}
        with Operations.context(MigrationContext.configure(conn)):
            mod.downgrade()
        cols = [c["name"] for c in sa.inspect(conn).get_columns("mention_enrichment")]
        assert cols == ["mention_id"]
        assert conn.execute(sa.text("SELECT COUNT(*) FROM mentions WHERE language = 'it'")).scalar() == 1   # dati intatti


def test_reptech_params_migration_creates_and_drops_the_table():
    """Salita e discesa su un database in memoria: tabella nuova, una riga per progetto."""
    import pytest
    import sqlalchemy as sa
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    mod = _migrazione("c5d6e7f8a9b0")
    assert mod.down_revision == "b4c5d6e7f8a9"
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(sa.text("CREATE TABLE projects (id INTEGER PRIMARY KEY)"))
        conn.execute(sa.text("INSERT INTO projects (id) VALUES (1), (2)"))
        with Operations.context(MigrationContext.configure(conn)):
            mod.upgrade()
        cols = {c["name"]: c for c in sa.inspect(conn).get_columns("reptech_params")}
        assert list(cols) == ["id", "project_id", "params", "updated_by", "updated_at"]
        assert not cols["project_id"]["nullable"] and not cols["params"]["nullable"] and cols["updated_by"]["nullable"]
        conn.execute(sa.text("INSERT INTO reptech_params (project_id, params) VALUES (1, '{}')"))
        assert conn.execute(sa.text("SELECT updated_at FROM reptech_params")).scalar() is not None
        with pytest.raises(sa.exc.IntegrityError):                       # un solo insieme di parametri per progetto
            with conn.begin_nested():
                conn.execute(sa.text("INSERT INTO reptech_params (project_id, params) VALUES (1, '{}')"))
        with Operations.context(MigrationContext.configure(conn)):
            mod.downgrade()
        assert "reptech_params" not in sa.inspect(conn).get_table_names()
        assert conn.execute(sa.text("SELECT COUNT(*) FROM projects")).scalar() == 2      # dati intatti


def test_reptech_params_model_matches_the_migration():
    """Le colonne del modello sono quelle create dalla migrazione."""
    from app.models import ReptechParams
    t = ReptechParams.__table__
    assert [c.name for c in t.columns] == ["id", "project_id", "params", "updated_by", "updated_at"]
    assert t.c.project_id.unique and not t.c.params.nullable and not t.c.updated_at.nullable


def test_score_method_migration_marks_existing_scores_as_class_value():
    """Salita e discesa su un database in memoria con le sole colonne che la migrazione tocca: le
    righe che hanno già uno score ricevono «classe», le altre restano vuote."""
    import sqlalchemy as sa
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    mod = _migrazione("d6e7f8a9b0c1")
    assert mod.down_revision == "c5d6e7f8a9b0"
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        for tabella, chiave in (("mention_enrichment", "mention_id"), ("mention_prediction", "id")):
            conn.execute(sa.text(f"CREATE TABLE {tabella} ({chiave} INTEGER PRIMARY KEY, sentiment_score FLOAT)"))
            conn.execute(sa.text(f"INSERT INTO {tabella} ({chiave}, sentiment_score) VALUES (1, 0.5), (2, NULL), (3, 0.0), (4, -1.0)"))
        with Operations.context(MigrationContext.configure(conn)):
            mod.upgrade()
        for tabella, chiave in (("mention_enrichment", "mention_id"), ("mention_prediction", "id")):
            righe = dict(conn.execute(sa.text(f"SELECT {chiave}, sentiment_score_method FROM {tabella}")).all())
            assert righe == {1: "classe", 2: None, 3: "classe", 4: "classe"}, tabella
        with Operations.context(MigrationContext.configure(conn)):
            mod.downgrade()
        for tabella, chiave in (("mention_enrichment", "mention_id"), ("mention_prediction", "id")):
            assert [c["name"] for c in sa.inspect(conn).get_columns(tabella)] == [chiave, "sentiment_score"]
            assert conn.execute(sa.text(f"SELECT COUNT(*) FROM {tabella} WHERE sentiment_score IS NOT NULL")).scalar() == 3


def test_non_private_accounts_migration_up_and_down():
    """Salita e discesa su un database in memoria: tabella nuova e due colonne facoltative."""
    import pytest
    import sqlalchemy as sa
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    mod = _migrazione("e7f8a9b0c1d2")
    assert mod.down_revision == "d6e7f8a9b0c1"
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(sa.text("CREATE TABLE projects (id INTEGER PRIMARY KEY)"))
        conn.execute(sa.text("CREATE TABLE mentions (id INTEGER PRIMARY KEY, author_handle TEXT)"))
        conn.execute(sa.text("CREATE TABLE mention_enrichment (mention_id INTEGER PRIMARY KEY, is_private_user BOOLEAN)"))
        conn.execute(sa.text("INSERT INTO projects (id) VALUES (1), (2)"))
        conn.execute(sa.text("INSERT INTO mentions (id, author_handle) VALUES (1, 'anna')"))
        conn.execute(sa.text("INSERT INTO mention_enrichment (mention_id, is_private_user) VALUES (1, 1)"))
        with Operations.context(MigrationContext.configure(conn)):
            mod.upgrade()
        cols = {c["name"]: c for c in sa.inspect(conn).get_columns("non_private_account")}
        assert list(cols) == ["id", "project_id", "channel", "channel_key", "handle", "handle_key", "category",
                              "note", "created_by", "created_at"]
        assert all(not cols[c]["nullable"] for c in ("project_id", "channel", "channel_key", "handle", "handle_key",
                                                     "category", "created_at"))
        assert cols["note"]["nullable"] and cols["created_by"]["nullable"]
        # le righe esistenti restano come sono: nessun tipo dichiarato, nessun motivo
        assert conn.execute(sa.text("SELECT author_type FROM mentions")).scalar() is None
        assert conn.execute(sa.text("SELECT is_private_user, non_private_reason FROM mention_enrichment")).one() == (1, None)
        ins = ("INSERT INTO non_private_account (project_id, channel, channel_key, handle, handle_key, category) "
               "VALUES (:p, 'Twitter', 'twitter', '@Corriere', 'corriere', 'testata')")
        conn.execute(sa.text(ins), {"p": 1})
        conn.execute(sa.text(ins), {"p": 2})                              # stesso account in un altro progetto
        assert conn.execute(sa.text("SELECT COUNT(created_at) FROM non_private_account")).scalar() == 2
        with pytest.raises(sa.exc.IntegrityError):                        # una sola voce per fonte + account
            with conn.begin_nested():
                conn.execute(sa.text(ins), {"p": 1})
        with Operations.context(MigrationContext.configure(conn)):
            mod.downgrade()
        assert "non_private_account" not in sa.inspect(conn).get_table_names()
        assert [c["name"] for c in sa.inspect(conn).get_columns("mentions")] == ["id", "author_handle"]
        assert [c["name"] for c in sa.inspect(conn).get_columns("mention_enrichment")] == ["mention_id", "is_private_user"]
        assert conn.execute(sa.text("SELECT COUNT(*) FROM mentions")).scalar() == 1      # dati intatti


def test_non_private_accounts_model_matches_the_migration():
    """Le colonne dei modelli sono quelle create dalla migrazione."""
    from app.models import Mention, MentionEnrichment, NonPrivateAccount
    t = NonPrivateAccount.__table__
    assert [c.name for c in t.columns] == ["id", "project_id", "channel", "channel_key", "handle", "handle_key",
                                           "category", "note", "created_by", "created_at"]
    assert not t.c.category.nullable and t.c.note.nullable and not t.c.created_at.nullable
    unici = [sorted(c.name for c in u.columns) for u in t.constraints if u.__class__.__name__ == "UniqueConstraint"]
    assert unici == [["channel_key", "handle_key", "project_id"]]
    assert Mention.__table__.c.author_type.nullable
    assert MentionEnrichment.__table__.c.non_private_reason.nullable


def test_reiteration_same_topic_migration_up_and_down():
    """Salita e discesa su un database in memoria: le reiterazioni già registrate (regola precedente,
    tutte sullo stesso argomento) sono marcate come tali, le altre interlocuzioni no."""
    import sqlalchemy as sa
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    mod = _migrazione("f2a3b4c5d6e7")
    assert mod.down_revision == "e1f2a3b4c5d6"
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(sa.text("CREATE TABLE interlocution (id INTEGER PRIMARY KEY, reiteration_of INTEGER)"))
        conn.execute(sa.text("INSERT INTO interlocution (id, reiteration_of) VALUES (1, NULL), (2, 1), (3, 2), (4, NULL)"))
        with Operations.context(MigrationContext.configure(conn)):
            mod.upgrade()
        righe = dict(conn.execute(sa.text("SELECT id, reiteration_same_topic FROM interlocution")).all())
        assert righe == {1: 0, 2: 1, 3: 1, 4: 0}
        conn.execute(sa.text("INSERT INTO interlocution (id) VALUES (5)"))             # predefinito: falso
        assert conn.execute(sa.text("SELECT reiteration_same_topic FROM interlocution WHERE id = 5")).scalar() == 0
        with Operations.context(MigrationContext.configure(conn)):
            mod.downgrade()
        assert [c["name"] for c in sa.inspect(conn).get_columns("interlocution")] == ["id", "reiteration_of"]
        assert conn.execute(sa.text("SELECT COUNT(*) FROM interlocution WHERE reiteration_of IS NOT NULL")).scalar() == 2


def test_interlocution_three_times_migration_up_and_down():
    """Salita e discesa su un database in memoria (SQLite: il vincolo si aggiunge e si toglie dentro
    `batch_alter_table`): cinque colonne vuote, chiave esterna verso `mentions` con ON DELETE SET NULL."""
    import sqlalchemy as sa
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    mod = _migrazione("a3b4c5d6e7f8")
    assert mod.down_revision == "f2a3b4c5d6e7"
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(sa.text("PRAGMA foreign_keys = ON"))
        conn.execute(sa.text("CREATE TABLE mentions (id INTEGER PRIMARY KEY)"))
        conn.execute(sa.text("CREATE TABLE interlocution (id INTEGER PRIMARY KEY, mention_id INTEGER REFERENCES mentions(id), "
                             "resolution_minutes FLOAT)"))
        conn.execute(sa.text("INSERT INTO mentions (id) VALUES (1), (2)"))
        conn.execute(sa.text("INSERT INTO interlocution (id, mention_id, resolution_minutes) VALUES (1, 1, 30.0)"))
        with Operations.context(MigrationContext.configure(conn)):
            mod.upgrade()
        nuove = ["intervention_mention_id", "intervention_at", "intervention_minutes", "entity_resolution_minutes",
                 "user_confirmation_minutes"]
        cols = {c["name"]: c for c in sa.inspect(conn).get_columns("interlocution")}
        assert list(cols) == ["id", "mention_id", "resolution_minutes", *nuove]
        assert all(cols[c]["nullable"] for c in nuove)
        assert conn.execute(sa.text("SELECT " + ", ".join(nuove) + " FROM interlocution")).one() == (None,) * 5
        assert conn.execute(sa.text("SELECT resolution_minutes FROM interlocution")).scalar() == 30.0   # invariato
        fk = [f for f in sa.inspect(conn).get_foreign_keys("interlocution")
              if f["constrained_columns"] == ["intervention_mention_id"]]
        assert len(fk) == 1 and fk[0]["referred_table"] == "mentions" and fk[0]["options"].get("ondelete") == "SET NULL"
        conn.execute(sa.text("UPDATE interlocution SET intervention_mention_id = 2"))
        conn.execute(sa.text("DELETE FROM mentions WHERE id = 2"))
        assert conn.execute(sa.text("SELECT intervention_mention_id FROM interlocution")).scalar() is None
        with Operations.context(MigrationContext.configure(conn)):
            mod.downgrade()
        assert [c["name"] for c in sa.inspect(conn).get_columns("interlocution")] == ["id", "mention_id", "resolution_minutes"]
        assert conn.execute(sa.text("SELECT mention_id, resolution_minutes FROM interlocution")).one() == (1, 30.0)


def test_mention_entity_evaluation_migration():
    """Salita e discesa su un database in memoria (D1-D4): la valutazione del contenuto passa alla
    coppia dell'ente principale, le altre coppie restano da valutare; le interlocuzioni diventano una
    per (contenuto, ente). In discesa resta solo l'interlocuzione dell'ente principale."""
    import pytest
    import sqlalchemy as sa
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    from app.reptech.pairs import EVAL_FIELDS

    mod = _migrazione("f8a9b0c1d2e3")
    assert mod.down_revision == "e7f8a9b0c1d2"
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        campi = ", ".join(f"{f} TEXT" for f in EVAL_FIELDS)
        conn.execute(sa.text(f"CREATE TABLE mention_enrichment (mention_id INTEGER PRIMARY KEY, target_entity TEXT, {campi})"))
        conn.execute(sa.text("CREATE TABLE mention_entity (id INTEGER PRIMARY KEY, project_id INTEGER, mention_id INTEGER, "
                             "entity_key TEXT, is_target BOOLEAN)"))
        conn.execute(sa.text("CREATE TABLE interlocution (id INTEGER PRIMARY KEY, mention_id INTEGER NOT NULL, "
                             "entity_key TEXT, UNIQUE (mention_id))"))
        conn.execute(sa.text("INSERT INTO mention_enrichment (mention_id, target_entity, sentiment_class, sentiment_score, "
                             "topics) VALUES (1, 'a', 'negativo', -0.5, '[\"conti\"]')"))
        conn.execute(sa.text("INSERT INTO mention_entity (id, project_id, mention_id, entity_key, is_target) "
                             "VALUES (1, 1, 1, 'a', 1), (2, 1, 1, 'b', 0)"))
        conn.execute(sa.text("INSERT INTO interlocution (id, mention_id, entity_key) VALUES (1, 1, 'a')"))
        with Operations.context(MigrationContext.configure(conn)):
            mod.upgrade()
        cols = [c["name"] for c in sa.inspect(conn).get_columns("mention_entity")]
        assert cols == ["id", "project_id", "mention_id", "entity_key", "is_target", *EVAL_FIELDS]
        indici = {i["name"]: i["column_names"] for i in sa.inspect(conn).get_indexes("mention_entity")}
        assert indici["ix_mention_entity_project_classified"] == ["project_id", "classified_at"]
        sel = "SELECT " + ", ".join(EVAL_FIELDS) + " FROM mention_entity WHERE entity_key = :k"
        a = conn.execute(sa.text(sel), {"k": "a"}).mappings().one()
        assert (a["sentiment_class"], a["sentiment_score"], a["topics"]) == ("negativo", -0.5, '["conti"]')
        assert all(a[f] is None for f in EVAL_FIELDS if f not in ("sentiment_class", "sentiment_score", "topics"))
        b = conn.execute(sa.text(sel), {"k": "b"}).mappings().one()
        assert all(b[f] is None for f in EVAL_FIELDS)                     # da valutare
        # una interlocuzione per (contenuto, ente)
        conn.execute(sa.text("INSERT INTO interlocution (id, mention_id, entity_key) VALUES (2, 1, 'b')"))
        with pytest.raises(sa.exc.IntegrityError):
            with conn.begin_nested():
                conn.execute(sa.text("INSERT INTO interlocution (id, mention_id, entity_key) VALUES (3, 1, 'a')"))
        assert conn.execute(sa.text("SELECT COUNT(*) FROM interlocution")).scalar() == 2
        with Operations.context(MigrationContext.configure(conn)):
            mod.downgrade()
        assert conn.execute(sa.text("SELECT id, mention_id, entity_key FROM interlocution")).all() == [(1, 1, "a")]
        assert [c["name"] for c in sa.inspect(conn).get_columns("mention_entity")] == [
            "id", "project_id", "mention_id", "entity_key", "is_target"]
        assert "ix_mention_entity_project_classified" not in {
            i["name"] for i in sa.inspect(conn).get_indexes("mention_entity")}
        unici = [u["column_names"] for u in sa.inspect(conn).get_unique_constraints("interlocution")]
        assert unici == [["mention_id"]]
        with pytest.raises(sa.exc.IntegrityError):                        # di nuovo una per contenuto
            with conn.begin_nested():
                conn.execute(sa.text("INSERT INTO interlocution (id, mention_id, entity_key) VALUES (4, 1, 'b')"))
        assert conn.execute(sa.text("SELECT sentiment_class FROM mention_enrichment")).scalar() == "negativo"   # intatto


def test_mention_entity_evaluation_model_matches_the_migration():
    """Colonne di valutazione sulla coppia con gli stessi tipi del contenuto; vincolo unico per coppia."""
    from app.models import Interlocution, MentionEnrichment, MentionEntity
    from app.reptech.pairs import EVAL_FIELDS
    me, enr = MentionEntity.__table__, MentionEnrichment.__table__
    for f in EVAL_FIELDS:
        assert me.c[f].nullable, f
        assert repr(me.c[f].type) == repr(enr.c[f].type), f
    assert any(i.name == "ix_mention_entity_project_classified"
               and [c.name for c in i.columns] == ["project_id", "classified_at"] for i in me.indexes)
    t = Interlocution.__table__
    assert not t.c.mention_id.unique
    unici = {u.name: [c.name for c in u.columns] for u in t.constraints if u.__class__.__name__ == "UniqueConstraint"}
    assert unici == {"uq_interlocution_mention_entity": ["mention_id", "entity_key"]}

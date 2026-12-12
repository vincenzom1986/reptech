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

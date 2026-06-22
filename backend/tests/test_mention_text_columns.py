from sqlalchemy import Text

from app.models import Mention


def test_mention_freetext_columns_are_unlimited_text():
    # These canonical fields are populated from arbitrary heterogeneous tool exports
    # (e.g. Brandwatch MediaTypeList can be a comma-separated list >500 chars). A fixed
    # VARCHAR limit makes Postgres raise StringDataRightTruncation (SQLite silently ignores
    # the limit, so unit tests never catch it). They must be unlimited Text.
    unlimited = [
        "source_tool", "channel", "external_id", "language",
        "media_type", "author_handle", "author_name", "country",
    ]
    table = Mention.__table__
    for name in unlimited:
        col_type = table.c[name].type
        assert isinstance(col_type, Text), f"Mention.{name} must be Text, got {col_type!r}"

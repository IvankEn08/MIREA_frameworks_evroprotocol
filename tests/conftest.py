from pathlib import Path

import pytest
from django.db import connection


@pytest.fixture(scope="session", autouse=True)
def legacy_tables(django_db_setup, django_db_blocker):
    """Создаёт legacy-таблицы только в изолированной тестовой базе Django."""
    schema = (Path(__file__).resolve().parents[1] / "sql" / "schema.sql").read_text(
        encoding="utf-8"
    )
    with django_db_blocker.unblock():
        with connection.cursor() as cursor:
            for statement in schema.split(";"):
                if statement.strip():
                    cursor.execute(statement)

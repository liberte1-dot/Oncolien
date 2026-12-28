"""`base` : adresse d'une base vierge ; chaque test tourne sur SQLite et, si ONCOLIEN_TEST_PG_URL est défini, sur PostgreSQL
(un schéma temporaire par test, supprimé ensuite)."""
import os
import uuid

import pytest

PG = os.getenv("ONCOLIEN_TEST_PG_URL")


@pytest.fixture(params=["sqlite"] + (["postgresql"] if PG else []))
def base(request, tmp_path):
    if request.param == "sqlite":
        yield str(tmp_path / "t.db")
        return
    import psycopg
    schema = "t_" + uuid.uuid4().hex[:10]
    with psycopg.connect(PG, autocommit=True) as c:
        c.execute(f"CREATE SCHEMA {schema}")
    sep = "&" if "?" in PG else "?"
    yield f"{PG}{sep}options=-csearch_path%3D{schema}"
    with psycopg.connect(PG, autocommit=True) as c:
        c.execute(f"DROP SCHEMA {schema} CASCADE")

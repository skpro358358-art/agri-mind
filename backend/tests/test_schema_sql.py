"""Static checks on the SQL migration (no running Postgres needed)."""
from pathlib import Path

import pytest

SQL = (Path(__file__).resolve().parents[2] / "db" / "migrations" / "001_init.sql").read_text()


def test_sql_parses():
    pglast = pytest.importorskip("pglast")
    stmts = pglast.parse_sql(SQL)
    assert len(stmts) > 40


@pytest.mark.parametrize("table", [
    "ref.markets", "ref.market_aliases", "mkt.market_prices", "ext.weather_daily",
    "ext.policy_events", "ml.forecasts", "app.users", "raw.ingestion_runs",
])
def test_core_tables_present(table):
    assert f"CREATE TABLE {table}" in SQL


def test_synthetic_flag_on_user_facing_tables():
    for t in ("mkt.market_prices", "ml.forecasts"):
        block = SQL.split(f"CREATE TABLE {t}")[1].split(");")[0]
        assert "is_synthetic" in block

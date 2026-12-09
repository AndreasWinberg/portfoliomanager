from datetime import date
from decimal import Decimal

from portfoliomanager.db import connect, create_schema
from portfoliomanager.forex import store_rates

rates = [
    (date(2026, 1, 1), "XTS", Decimal("1.2345")),
    (date(2026, 1, 2), "XTS", Decimal("1.3452")),
    (date(2026, 1, 3), "XTS", Decimal("1.4523")),
]


def _count(conn) -> int:
    query = "SELECT count(*) FROM forex WHERE currency = 'XTS'"
    return conn.execute(query).fetchone()[0]


def test_store_rates_idempotent() -> None:
    with connect() as conn:
        create_schema(conn)
        store_rates(conn, rates)
        assert _count(conn) == 3
        store_rates(conn, rates)
        assert _count(conn) == 3
        conn.rollback()
        assert _count(conn) == 0

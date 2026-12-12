from datetime import date

from portfoliomanager.db import connect, create_schema
from portfoliomanager.universe import mark_seen, store_shares

shares = [
    {
        "lei": "TEST0000000000000001",
        "country": "SE",
        "isin": "SETEST000001",
        "venue": "XSTO",
        "currency": "SEK",
        "term_date": date(2026, 12, 31),
    },
    {
        "lei": "TEST0000000000000001",
        "country": "SE",
        "isin": "SETEST000002",
        "venue": "XSTO",
        "currency": "SEK",
        "term_date": None,
    },
    {
        "lei": "TEST0000000000000002",
        "country": "SE",
        "isin": "SETEST000003",
        "venue": "XSTO",
        "currency": "SEK",
        "term_date": None,
    },
]


def _counts(conn) -> tuple[int, int, int, int]:
    companies = conn.execute(
        "SELECT count(*) FROM companies WHERE lei LIKE 'TEST%'"
    ).fetchone()[0]
    securities = conn.execute(
        "SELECT count(*) FROM securities WHERE isin LIKE 'SETEST%'"
    ).fetchone()[0]
    seen = conn.execute(
        "SELECT count(*) FROM securities "
        "WHERE isin LIKE 'SETEST%' "
        "AND last_seen = current_date"
    ).fetchone()[0]
    inactive = conn.execute(
        "SELECT count(*) FROM securities "
        "WHERE isin LIKE 'SETEST%' "
        "AND inactive_date IS NOT NULL"
    ).fetchone()[0]

    return companies, securities, seen, inactive


def test_universe_idempotent() -> None:
    with connect() as conn:
        create_schema(conn)
        assert _counts(conn) == (0, 0, 0, 0)
        store_shares(conn, shares)
        assert _counts(conn) == (2, 3, 0, 1)
        mark_seen(conn, shares)
        assert _counts(conn) == (2, 3, 3, 1)
        store_shares(conn, shares)
        assert _counts(conn) == (2, 3, 3, 1)
        mark_seen(conn, shares)
        assert _counts(conn) == (2, 3, 3, 1)
        conn.rollback()
        assert _counts(conn) == (0, 0, 0, 0)

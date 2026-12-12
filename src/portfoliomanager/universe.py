import logging
from datetime import date

import psycopg

log = logging.getLogger(__name__)


def store_shares(conn: psycopg.Connection, shares: list[dict]) -> None:
    companies = {s["lei"]: s["country"] for s in shares}
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO companies (lei, country) "
            "VALUES (%s, %s) "
            "ON CONFLICT (lei) DO NOTHING",
            companies.items(),
        )
        ids = dict(cur.execute("SELECT lei, id FROM companies").fetchall())
        securities = [
            (ids[s["lei"]], s["isin"], s["venue"], s["currency"], s["term_date"])
            for s in shares
        ]
        cur.executemany(
            "INSERT INTO securities (company_id, isin, venue, currency, inactive_date) "
            "VALUES (%s, %s, %s, %s, %s) "
            "ON CONFLICT (isin) DO NOTHING",
            securities,
        )


def mark_seen(conn: psycopg.Connection, shares: list[dict]) -> None:
    isins = [s["isin"] for s in shares]
    terminated = [
        (s["term_date"], s["isin"]) for s in shares if s["term_date"] is not None
    ]
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE securities SET last_seen = %s WHERE isin = ANY(%s)",
            (date.today(), isins),
        )
        cur.executemany(
            "UPDATE securities "
            "SET inactive_date = %s "
            "WHERE isin = %s AND inactive_date IS NULL",
            terminated,
        )

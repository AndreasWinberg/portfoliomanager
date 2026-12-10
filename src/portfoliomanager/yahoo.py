from datetime import date

import psycopg
import yfinance as yf

from portfoliomanager.db import connect


def find_ticker(isin: str) -> str | None:
    try:
        ticker = yf.Ticker(isin).ticker
        return ticker
    except ValueError:
        return None


def unchecked_isins(conn: psycopg.Connection, limit: int) -> list[str]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT isin FROM securities WHERE ticker_checked IS NULL LIMIT %s",
            (limit,),
        )
        return [row[0] for row in cur.fetchall()]


def store_tickers(conn: psycopg.Connection, results: list[tuple]) -> None:
    with conn.cursor() as cur:
        cur.executemany(
            "UPDATE securities SET ticker = %s, ticker_checked = %s WHERE isin = %s ",
            results,
        )


def update_tickers(batch_size: int = 500) -> tuple[int, int]:
    checked = 0
    found = 0
    with connect() as conn:
        total = conn.execute(
            "SELECT COUNT(*) FROM securities WHERE ticker_checked IS NULL"
        ).fetchone()[0]
    while True:
        with connect() as conn:
            isins = unchecked_isins(conn, batch_size)
            if not isins:
                break
        results = [(find_ticker(isin), date.today(), isin) for isin in isins]
        with connect() as conn:
            store_tickers(conn, results)
        found += sum(ticker is not None for ticker, _, _ in results)
        checked += len(results)
        print(
            f"Checked {checked}/{total} tickers, "
            f"found {found}, "
            f"not found {checked - found}",
            end="\r",
            flush=True,
        )
    print()
    return checked, found


def price_starts(conn: psycopg.Connection) -> list[tuple]:
    return conn.execute(
        "SELECT s.id, s.ticker, MAX(p.price_date) "
        "FROM securities s "
        "LEFT JOIN prices p ON p.security_id = s.id "
        "WHERE s.ticker IS NOT NULL "
        "GROUP BY s.id, s.ticker"
    ).fetchall()

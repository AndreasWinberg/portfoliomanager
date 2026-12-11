from datetime import date, timedelta

import pandas as pd
import psycopg
import yfinance as yf

from portfoliomanager.db import connect

MINOR_UNITS = {
    "GBp": ("GBP", 100),
    "ZAc": ("ZAR", 100),
    "ILA": ("ILS", 100),
}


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


def update_prices() -> tuple[int, int, int]:
    updated = 0
    skipped = 0
    with connect() as conn:
        starts = price_starts(conn)
    total = len(starts)
    for security_id, ticker, last_date in starts:
        result = fetch_history(ticker, last_date)
        if result is None:
            continue
        history, currency = result
        prices, splits, dividends = history_rows(security_id, history, currency)
        try:
            with connect() as conn:
                store_prices(conn, prices)
                store_splits(conn, splits)
                store_dividends(conn, dividends)
        except psycopg.Error as e:
            print(f"\nError storing data for {ticker}: {e}")
            skipped += 1
            continue
        updated += 1
        print(
            f"Updated {updated}/{total} securities",
            end="\r",
            flush=True,
        )
    print()
    return updated, skipped, total


def price_starts(conn: psycopg.Connection) -> list[tuple]:
    return conn.execute(
        "SELECT s.id, s.ticker, MAX(p.price_date) "
        "FROM securities s "
        "LEFT JOIN prices p ON p.security_id = s.id "
        "WHERE s.ticker IS NOT NULL "
        "GROUP BY s.id, s.ticker"
    ).fetchall()


def fetch_history(
    ticker: str, last_date: date | None
) -> tuple[pd.DataFrame, str] | None:
    t = yf.Ticker(ticker)
    end = date.today()
    if last_date is None:
        history = t.history(period="max", end=end, auto_adjust=False)
    else:
        start = last_date + timedelta(days=1)
        if start >= end:
            return None
        history = t.history(start=start, end=end, auto_adjust=False)
    if history.empty:
        return None
    return history, t.history_metadata["currency"]


def history_rows(
    security_id: int, history: pd.DataFrame, currency: str
) -> tuple[list[tuple], list[tuple], list[tuple]]:
    factor = 1.0
    prices = []
    splits = []
    dividends = []
    currency, divisor = MINOR_UNITS.get(currency, (currency, 1))
    for day, close, volume, split, dividend in reversed(
        list(
            zip(
                history.index.date,
                history["Close"],
                history["Volume"],
                history["Stock Splits"],
                history["Dividends"],
                strict=True,
            )
        )
    ):
        prices.append(
            (
                security_id,
                day,
                float(f"{close * factor / divisor:.7g}"),
                round(volume / factor),
                currency,
            )
        )
        if dividend:
            dividends.append(
                (
                    security_id,
                    "dividend",
                    float(f"{dividend * factor / divisor:.7g}"),
                    day,
                    currency,
                )
            )
        if split:
            factor *= split
            splits.append((security_id, day, float(split)))
    return prices, splits, dividends


def store_prices(conn: psycopg.Connection, prices: list[tuple]) -> None:
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO prices "
            "(security_id, price_date, close_price, volume, currency) "
            "VALUES (%s, %s, %s, %s, %s) "
            "ON CONFLICT (security_id, price_date) DO NOTHING",
            prices,
        )


def store_splits(conn: psycopg.Connection, splits: list[tuple]) -> None:
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO splits (security_id, split_date, split_ratio) "
            "VALUES (%s, %s, %s) "
            "ON CONFLICT (security_id, split_date) DO NOTHING",
            splits,
        )


def store_dividends(conn: psycopg.Connection, dividends: list[tuple]) -> None:
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO corporate_actions "
            "(security_id, action_type, amount, action_date, currency) "
            "VALUES (%s, %s, %s, %s, %s) "
            "ON CONFLICT (security_id, action_type, action_date) DO NOTHING",
            dividends,
        )

import logging
import math
import sys
from datetime import date, timedelta

import pandas as pd
import psycopg
import yfinance as yf

from portfoliomanager.db import connect

log = logging.getLogger(__name__)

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
        if sys.stdout.isatty():
            print(
                f"Checked {checked}/{total} tickers, "
                f"found {found}, "
                f"not found {checked - found}",
                end="\r",
                flush=True,
            )
    if sys.stdout.isatty():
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
            log.warning("Error storing data for %s: %s", ticker, e)
            skipped += 1
            continue
        updated += 1
        if sys.stdout.isatty():
            print(f"Updated {updated}/{total} securities", end="\r", flush=True)
    if sys.stdout.isatty():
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


def fetch_statements(ticker: str) -> tuple[pd.DataFrame, pd.DataFrame, str] | None:
    t = yf.Ticker(ticker)
    income = t.income_stmt
    balance = t.balance_sheet
    currency = t.info.get("financialCurrency")
    if income.empty or balance.empty or currency is None:
        return None
    return income, balance, currency


def _value(table: pd.DataFrame, item: str, period: pd.Timestamp) -> float | None:
    if item not in table.index or period not in table.columns:
        return None
    value = table.loc[item, period]
    if pd.isna(value):
        return None
    return float(value)


def report_rows(
    company_id: int,
    income: pd.DataFrame,
    balance: pd.DataFrame,
    currency: str,
    splits: list[tuple],
) -> list[tuple]:
    rows = []
    for period in balance.columns:
        shares = _value(balance, "Ordinary Shares Number", period)
        if shares is not None:
            factor = math.prod(
                float(ratio) for day, ratio in splits if day > period.date()
            )
            shares = shares / factor
        total_equity = _value(balance, "Stockholders Equity", period)
        assets = _value(balance, "Total Assets", period)
        debt = _value(balance, "Total Debt", period)
        net_income_parent = _value(income, "Net Income Common Stockholders", period)
        revenue = _value(income, "Operating Revenue", period)
        if net_income_parent is None and shares is None and total_equity is None:
            continue
        rows.append(
            (
                company_id,
                "annual",
                (period + pd.DateOffset(months=4)).date(),
                period.date(),
                int(shares) if shares is not None else None,
                net_income_parent,
                total_equity,
                None,
                revenue,
                assets,
                debt,
                currency,
            )
        )
    return rows


def store_reports(conn: psycopg.Connection, reports: list[tuple]) -> None:
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO reports "
            "(company_id, report_type, report_date, period_end, shares, "
            "net_income_parent, total_equity, dividend, "
            "revenue, assets, debt, currency) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (company_id, report_type, period_end) DO NOTHING",
            reports,
        )


def report_starts(conn: psycopg.Connection) -> list[tuple]:
    return conn.execute(
        "SELECT c.id, MIN(s.ticker) "
        "FROM companies c "
        "JOIN securities s ON s.company_id = c.id AND s.ticker IS NOT NULL "
        "GROUP BY c.id"
    ).fetchall()


def update_reports() -> tuple[int, int, int]:
    updated = 0
    skipped = 0
    with connect() as conn:
        starts = report_starts(conn)
    total = len(starts)
    for company_id, ticker in starts:
        result = fetch_statements(ticker)
        if result is None:
            continue
        income, balance, currency = result
        with connect() as conn:
            splits = splits_for(conn, ticker)
        rows = report_rows(company_id, income, balance, currency, splits)
        try:
            with connect() as conn:
                store_reports(conn, rows)
        except psycopg.Error as e:
            log.warning("Error storing data for %s: %s", ticker, e)
            skipped += 1
            continue
        updated += 1
        if sys.stdout.isatty():
            print(f"Updated {updated}/{total} reports", end="\r", flush=True)
    if sys.stdout.isatty():
        print()
    return updated, skipped, total


def splits_for(conn: psycopg.Connection, ticker: str) -> list[tuple]:
    return conn.execute(
        "SELECT DISTINCT sp.split_date, sp.split_ratio "
        "FROM splits sp JOIN securities s ON sp.security_id = s.id "
        "WHERE s.ticker = %s",
        (ticker,),
    ).fetchall()

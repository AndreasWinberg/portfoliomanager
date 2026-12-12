import logging
from pathlib import Path

from portfoliomanager import db, firds, forex, universe, yahoo


def main() -> int:
    logging.basicConfig(
        filename="pm.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    shares, invalid = firds.latest_shares(Path("data"))
    rates = forex.read_rates()
    with db.connect() as conn:
        db.create_schema(conn)
        universe.store_shares(conn, shares)
        universe.mark_seen(conn, shares)
        forex.store_rates(conn, rates)
    print(f"{len(shares)} shares, {invalid} invalid, {len(rates)} forex rates")
    checked, found = yahoo.update_tickers()
    print(f"{checked} tickers checked, {found} found")
    updated, skipped, total = yahoo.update_prices()
    print(f"{updated}/{total} prices updated, {skipped} skipped")
    updated, skipped, total = yahoo.update_reports()
    print(f"{updated}/{total} reports updated, {skipped} skipped")
    return 0

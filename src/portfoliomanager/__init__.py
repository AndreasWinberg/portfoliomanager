import logging
from pathlib import Path

from portfoliomanager import db, firds, forex, universe, yahoo


class LevelCounter(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.counts: dict[str, int] = {}

    def emit(self, record: logging.LogRecord) -> None:
        self.counts[record.levelname] = self.counts.get(record.levelname, 0) + 1


def main() -> int:
    logging.basicConfig(
        filename="pm.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    counter = LevelCounter()
    logging.getLogger().addHandler(counter)
    print("Loading universe (FIRDS) and exchange rates (ECB)...")
    shares, invalid = firds.latest_shares(Path("data"))
    rates = forex.read_rates()
    with db.connect() as conn:
        db.create_schema(conn)
        universe.store_shares(conn, shares)
        universe.mark_seen(conn, shares)
        forex.store_rates(conn, rates)
    print(f"{len(shares)} shares, {invalid} invalid, {len(rates)} forex rates")
    print("Looking up Yahoo tickers...")
    checked, found = yahoo.update_tickers()
    print(f"{checked} tickers checked, {found} found")
    print("Fetching prices, splits and dividends from Yahoo...")
    updated, skipped, total = yahoo.update_prices()
    print(f"{updated}/{total} prices updated, {skipped} skipped")
    print("Fetching annual reports from Yahoo...")
    updated, skipped, total = yahoo.update_reports()
    print(f"{updated}/{total} reports updated, {skipped} skipped")
    print(
        f"{counter.counts.get('WARNING', 0)} warnings, "
        f"{counter.counts.get('ERROR', 0)} errors, see pm.log"
    )
    return 0

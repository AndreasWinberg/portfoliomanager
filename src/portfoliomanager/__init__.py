from pathlib import Path

from portfoliomanager import db, firds, forex, universe


def main() -> int:
    shares, invalid = firds.latest_shares(Path("data"))
    rates = forex.read_rates()
    with db.connect() as conn:
        db.create_schema(conn)
        universe.store_shares(conn, shares)
        forex.store_rates(conn, rates)
    print(f"{len(shares)} shares, {invalid} invalid, {len(rates)} forex rates")
    return 0

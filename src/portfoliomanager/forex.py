import logging
from datetime import date
from decimal import Decimal
from xml.etree.ElementTree import fromstring

import httpx
import psycopg

log = logging.getLogger(__name__)

ECB_URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.xml"
NS = "{http://www.ecb.int/vocabulary/2002-08-01/eurofxref}"


def read_rates() -> list[tuple]:
    response = httpx.get(ECB_URL)
    response.raise_for_status()
    root = fromstring(response.content)
    rates = []
    for day in root.iter(f"{NS}Cube"):
        if "time" not in day.attrib:
            continue
        for cube in day:
            rates.append(
                (
                    date.fromisoformat(day.attrib["time"]),
                    cube.attrib["currency"],
                    Decimal(cube.attrib["rate"]),
                )
            )
    if not rates:
        raise ValueError("No rates found in ECB data")
    return rates


def store_rates(conn: psycopg.Connection, rates: list[tuple]) -> None:
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO forex (forex_date, currency, per_euro_rate) "
            "VALUES (%s, %s, %s) "
            "ON CONFLICT (forex_date, currency) DO NOTHING",
            rates,
        )

from datetime import date

import pandas as pd

from portfoliomanager import yahoo

history = pd.DataFrame(
    {
        "Close": [100.0, 101.0, 102.0],
        "Volume": [1000, 1100, 1000],
        "Stock Splits": [0.0, 0.0, 2.0],
        "Dividends": [0.0, 1.0, 0.0],
    },
    index=pd.to_datetime(["2023-01-01", "2023-01-02", "2023-01-03"]),
)


def test_history_rows() -> None:
    prices, splits, dividends = yahoo.history_rows(1, history, "SEK")

    assert prices == [
        (1, date(2023, 1, 3), 102.0, 1000, "SEK"),
        (1, date(2023, 1, 2), 202.0, 550, "SEK"),
        (1, date(2023, 1, 1), 200.0, 500, "SEK"),
    ]
    assert splits == [(1, date(2023, 1, 3), 2.0)]

    assert dividends == [(1, "dividend", 2.0, date(2023, 1, 2), "SEK")]

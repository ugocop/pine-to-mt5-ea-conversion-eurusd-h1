# Data source

- Symbol: EURUSD, timeframe H1, mid OHLC (bid/ask midpoint: `close` equals `(bid_c + ask_c) / 2` in the source archive) with tick volume.
- Feed: Oanda practice API (v20), exported from Ugo's local bar archive (`EUR_USD/H1.parquet`).
- Export date: 2026-12-09.
- Timezone: UTC, `time` is the bar open time.
- Window: 2019-01-01 22:00 to 2024-11-29 21:00 UTC, 36,860 bars. No synthetic bars in this window (`is_synthetic` is false for every row).
- Prices are mid prices, so spread and slippage are charged separately in the backtest.
- Weekend gaps are left as gaps (not filled). No rows were edited.

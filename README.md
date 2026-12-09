# Pine v6 Strategy → MT5 Expert Advisor Conversion (EURUSD H1)

## What this is

A Pine v6 Supertrend + EMA strategy, the MetaTrader 5 Expert Advisor that converts it, and a Python reference backtester with a parity harness. The three follow one written rule set: an EMA trend filter, a Supertrend flip, and an ATR stop and target, one position at a time. This is a coding showcase for an MT5 / Pine-to-MT5 conversion offer. The Python numbers below are the reference run on the committed EURUSD H1 file.

## Features

- MQL5 source split into small includes, a set file, an input map and the same rules in plain language.
- The Pine v6 `strategy()` file is the stand-in for a client original. PORT comment blocks mark the same ten pieces of logic in the Pine file and in the MQL5 files.
- Supertrend, Wilder ATR and EMA are written out in MQL5. MT5 has no Supertrend, and `iATR` is a simple average of true range, not Pine `ta.atr`.
- A differences table (fills, costs, sizing, the intrabar path, history length) and a parity harness. The Pine file compiles in Pine v6 on TradingView (no errors/warnings). The MQL5 EA compiles in MetaEditor with 0 errors and 0 warnings, and its signals match the Python golden bars in the MT5 Strategy Tester (see below).
- Python reference: fixed costs, one in-sample / out-of-sample split, no optimisation. The result is reported as calculated, including where it is negative.
- Offline files only. No broker API, no webhooks, no orders sent anywhere.

## How to run

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python run_reference.py --config config.yaml
```

Open `outputs/report.html`. Then:

```bash
pytest -q
python tools/check_pine_static.py
python tools/check_mql5_static.py
```

Optional: `python run_reference.py --config config.yaml --split 2023-01-01` overrides the split date. `python tools/export_mt5_import.py` writes `outputs/EURUSD_H1_mt5_import.csv` (not committed). `python tools/compare_parity.py --journal <Experts log> --golden outputs/golden_bars.csv` diffs a journal against the golden bars. `--time-shift-hours` is added to each journal timestamp before the match, for a broker clock against the UTC golden file.

TradingView: open the Pine Editor, paste `pine/SupertrendEMAStrategy.pine`, and add it to a chart. Use EURUSD, 1 hour. The strategy settings are in the `strategy()` header (`initial_capital=10000`, `process_orders_on_close=true`, `slippage=5`, `margin_long=3.33`, `margin_short=3.33`).

MetaTrader 5: copy `mql5/Experts` and `mql5/Include` into the terminal's MQL5 data folder (the EA was compiled from `MQL5\Experts\Showcase6\`), compile `PineSupertrendEA.mq5` in MetaEditor, and load `sets/EURUSD_H1.set`. `mql5/Scripts/ImportEURUSD_H1.mq5` builds the custom symbol the tester run below used.

## Strategy rules

EURUSD H1 in the sample file. The code does not hard-code the symbol. There is no session filter. Bar time is the bar open, UTC. Bars are oldest first.

True range on the first bar is high − low. After that it is the maximum of high − low, the absolute distance from high to the previous close, and the absolute distance from low to the previous close. ATR is the Wilder RMA of true range: the seed is the simple average of the first `length` values, then `(previous * (length − 1) + value) / length`. The stop/target ATR uses length 14. The Supertrend ATR uses length 10. The EMA of close uses `alpha = 2 / (length + 1)` and is seeded with the first close (length 200).

Supertrend follows the Pine v6 reference for `ta.supertrend`: source is the average of high and low, bands are source ± factor × ATR (factor 3.0), a band only loosens when the previous close has crossed it, and `nz(na)` is 0. Direction −1 is an up-trend and +1 is a down-trend. A flip up is direction changing from +1 to −1. A flip down is the opposite.

A flip is acted on only when the bar index is at least 1000. A long needs a flip up and a close above the EMA. A short needs a flip down and a close below the EMA. Either side can be switched off. Before the warm-up a flip is logged `warmup`. A disabled side is `side_disabled`. The wrong side of the EMA is `filtered_ema`. A flip that passes is `traded`.

On each bar the engine checks a stop or target for a position opened on an earlier bar, using that bar's open, high and low. At the close, an opposite flip closes the position at the close. If the book is then flat and a signal is present, it opens at that close. The stop and target are fixed from the signal-bar close and ATR14: distance is 1.5 × ATR, and the target is 2.0 times that distance. They do not trail. One position. A reversal closes first and then opens, both at the same close. On the last bar an open position is closed at the close (`end_of_data`). A position is not stopped out on its own entry bar.

If the bar opens through the stop, the exit is the open. Else if it opens through the target, the exit is the open. If both the stop and the target are touched inside the bar, the path is the TradingView broker-emulator assumption: when the open is closer to the high the path is open → high → low → close; otherwise, including a tie, open → low → high → close. The level touched first wins. MetaTrader 5 uses the tester's ticks, so it can differ.

The file is mid prices. Each fill pays `(spread_pips / 2 + slippage_pips) * pip_size` (0.8 / 2 + 0.1 = 0.5 pip). A long entry is the close plus that cost and a long exit is the raw level minus it. A short is the mirror. R is the cost-adjusted price move divided by the raw ATR distance. Equity starts at 10,000 and compounds at 1% of equity per 1R.

Seed convergence on this file: the indicators were computed on the full series and again starting 1,500 bars later. After a further 1,500 bars, over the next 20,000 bars, the EMA max absolute difference is 2.361e-09, the ATR14 max absolute difference is 0.000e+00, and the Supertrend direction agrees on 100.000000% of those bars.

## Conversion notes: Pine → MQL5

The longer table is in `docs/conversion_map.md`.

| Topic | What changes in the port |
| --- | --- |
| ATR | Pine `ta.atr` is a Wilder RMA. MT5 `iATR` is a simple average, so the EA does not call it. |
| Supertrend | MT5 has none. `Indicators.mqh` follows the Pine reference, including `na` / `nz` on the early bars. Direction −1 stays "up". |
| EMA | Seeded with the first close, as `ta.ema` does, not with an SMA. |
| Fills | Pine `process_orders_on_close` fills at the signal bar's close. The EA sends a market order on the first tick of the next bar. |
| Stop and target | Both sides use the signal-bar close and ATR14. The EA does not rebuild them from the fill price. |
| Costs | Pine `slippage=5` is 5 ticks (0.5 pip) and is aimed at market orders. The reference charges 0.5 pip on every fill, including stop and target. MT5 charges the broker's spread and slippage. |
| Size | Pine sizes units. The EA sizes lots from tick value and the volume step, and skips a size below the minimum lot. The reference compounds equity in R. |
| Intrabar path | The reference uses the TradingView open/high/low assumption when stop and target are both touched. MT5 follows ticks. |
| History | The EA seeds from the last `InpHistoryBars` (3000) closed bars and refuses to start with fewer than 1,002. `bars_processed` in the EA is the 0-based bar index, so `bars_processed >= InpWarmupBars` is the same gate as Python `i >= 1000`. |
| Stops level | If the stop or target is inside the symbol's stops or freeze distance, the EA logs `skip: stops invalid` and does not send the order. Pine has no equivalent. |
| Account | Hedging: one position for this symbol and magic `20261209`. On a netting account the symbol has a single position, and the EA does not manage one opened under another magic. |

## Input map

| config.yaml | Pine | MQL5 | Default |
| --- | --- | --- | --- |
| ema_len | i_ema_len | InpEmaLen | 200 |
| st_period | i_st_period | InpStPeriod | 10 |
| st_factor | i_st_factor | InpStFactor | 3.0 |
| atr_len | i_atr_len | InpAtrLen | 14 |
| sl_atr | i_sl_atr | InpSlAtr | 1.5 |
| rr | i_rr | InpRR | 2.0 |
| risk_percent | i_risk_percent | InpRiskPercent | 1.0 |
| warmup_bars | i_warmup_bars | InpWarmupBars | 1000 |
| allow_long | i_allow_long | InpAllowLong | true |
| allow_short | i_allow_short | InpAllowShort | true |

Python-only: `data_path`, `symbol`, `timeframe`, `pip_size` 0.0001, `spread_pips` 0.8, `slippage_pips` 0.1, `start_equity` 10000, `split_date` 2023-01-01, `output_dir`, `golden_bars` 500.

MQL5-only: `InpMagic` 20261209, `InpDeviationPoints` 10, `InpHistoryBars` 3000, `InpLogSignals` false, `InpComment` PineSupertrendEA.

Pine-only: `i_show_lines` true.

## PORT map

| PORT block | Pine | MQL5 | Python |
| --- | --- | --- | --- |
| true_range | `ta.atr` line | `Indicators.mqh` `TrueRange` | `indicators.true_range` |
| rma | `ta.atr` line | `Indicators.mqh` `RmaUpdate` | `indicators.rma` |
| ema | `ta.ema` | `Indicators.mqh` `EmaUpdate` | `indicators.ema` |
| supertrend | `ta.supertrend` | `Indicators.mqh` `SupertrendUpdate` | `supertrend.supertrend` |
| flip | `flip_up` / `flip_down` | `Signals.mqh` `FlipDirection` | `strategy.flip_from_direction` |
| signal | long and short conditions | `Signals.mqh` `SignalFromFlip` | `strategy.status_for_flip` |
| sl_tp | stop and target | `Signals.mqh` `StopTarget` | `strategy.sl_tp_for_signal` |
| sizing | `math.floor` quantity | `Sizing.mqh` `LotsForRisk` | `engine.update_equity` (R, not lots) |
| flip_exit | `strategy.close` | `Execution.mqh` `CloseOurPosition` | flip close inside `engine.run_backtest` |
| entry | `strategy.entry` and `strategy.exit` | `Execution.mqh` `SendEntry` | open inside `engine.run_backtest` |

## Parity harness

`outputs/golden_bars.csv` holds the last 500 bars of the reference run: time (bar open, `YYYY-MM-DD HH:MM`), close, EMA, ATR14, Supertrend ATR, Supertrend line, direction, flip (1 / −1 / 0), signal after the EMA filter, warm-up and allow flags (1 / −1 / 0), and stop/target (empty when the signal is 0). With `InpLogSignals` true the EA prints one `PARITY,...` line per processed closed bar, same fields, same order.

`tools/compare_parity.py` finds those lines (the journal may be UTF-16 and may carry a timestamp and the EA name in front of the token), matches on time, accepts prices within `--tol` (default 1e-5), and requires direction, flip and signal to be exact. It exits 0 only when at least 95% of the golden rows are present and nothing mismatches. In this build that tool was tested on fixtures made from the golden file itself. That is a format and logic test, not an MT5 result.

Steps for a person with MetaTrader 5:

1. `python tools/export_mt5_import.py` writes `outputs/EURUSD_H1_mt5_import.csv` (tab-separated, header `<DATE> <TIME> <OPEN> <HIGH> <LOW> <CLOSE> <TICKVOL> <VOL> <SPREAD>`, date `YYYY.MM.DD`, time `HH:MM:SS`, volume and spread 0). This follows the layout of MT5's own bar export. The script `mql5/Scripts/ImportEURUSD_H1.mq5` reads it and builds the custom symbol (see the MT5 section below).
2. In MT5: create a custom symbol (for example `EURUSD_OANDA`), import the bars into it, open an H1 chart.
3. Compile `PineSupertrendEA.mq5` in MetaEditor (target: 0 errors), load `sets/EURUSD_H1.set`, set `InpLogSignals = true`.
4. Strategy Tester on the custom symbol, H1, model "Open prices only", 2019.01.01 – 2024.11.30, deposit 10,000. This checks indicator and signal parity, not tick-level stop/target behaviour. `OnInit` returns `INIT_FAILED` unless at least `InpWarmupBars + 2` closed bars are already on the symbol, so a history that starts on the first test date can fail until the start is moved forward or the warm-up bars are already imported.
5. Save the Experts log of the run and run `compare_parity.py` against `outputs/golden_bars.csv`.

| Check | Status |
| --- | --- |
| Python pytest | run, 17 passed |
| Pine static check | run |
| MQL5 static check | run |
| TradingView compile (Pine v6) | done, no errors or warnings |
| MetaEditor compile | done, 0 errors, 0 warnings |
| MT5 parity run | done, 499 of 500 golden rows compared, 0 mismatches |
| MT5 Strategy Tester report | done, 506 trades (two models, see below) |

`tools/check_pine_static.py` and `tools/check_mql5_static.py` are text checks. Neither is a compiler.

## MetaEditor compile and MT5 Strategy Tester

**Compile.** `PineSupertrendEA.mq5` compiles in MetaEditor (build 6361) with 0 errors and 0 warnings (log: `docs/mt5_metaeditor_compile_log.txt`). The first compile found 5 errors, all error 293 ("objects are passed by reference only"): `BarValue` structs passed by value in `Indicators.mqh` (`NzValue`, `TrueRange`, `SupertrendUpdate`). The fix adds `&` to those parameters and changes nothing else. The static check script did not catch this, which is the reason it is not a compiler.

![MetaEditor compile log](docs/screenshots/07_mt5_metaeditor_compile.png)

The image is a capture of the MetaEditor window on Ugo's Mac: the `PineSupertrendEA.mq5` source and the Errors tab after a compile from the GUI (F7), showing "0 errors, 0 warnings". The Navigator and a second open tab of another file were cropped out.

**Tester setup.** Custom symbol `EURUSD_OANDA` (6 digits, 24-hour sessions, fixed 0.8 pip spread) loaded with the 36,860 bars of `data/EURUSD_H1.csv` through `mql5/Scripts/ImportEURUSD_H1.mq5`. Each H1 bar is stored as one M1 bar at the H1 open, so MT5 builds H1 bars with exactly the file's open, high, low and close. EA inputs are `sets/EURUSD_H1.set`. Test period 2019.03.01 to 2024.11.30, deposit 10,000 USD, risk 1% per trade. The EA reads the history before the start date as warm-up, so the tester starts after the first 1,000 bars (the Python reference's first trade is on 2019-03-01 too). The tester reported account leverage 1:500. Reports are in `outputs/mt5/`.

| MT5 Strategy Tester | 1 minute OHLC | Open prices only |
| --- | --- | --- |
| Total net profit (USD) | -384.13 | -93.43 |
| Profit factor | 0.99 | 1.00 |
| Total trades | 506 | 506 |
| Profit trades | 172 (33.99%) | 173 (34.19%) |
| Balance drawdown, maximal | 3 863.67 (31.52%) | 3 863.67 (31.52%) |
| Equity drawdown, maximal | 4 006.82 (32.35%) | 4 006.82 (32.35%) |
| History quality | 12% | 12% |

![MT5 Strategy Tester](docs/screenshots/08_mt5_strategy_tester.png)

The image is a capture of the Strategy Tester panel in the MT5 terminal on Ugo's Mac, Backtest tab, for the 1 minute OHLC run on the custom symbol `EURUSD_OANDA`. The chart, the Navigator and the account area were cropped out.

**Parity against the Python reference.**

- Signals: `compare_parity.py` on the Experts journal of the open-prices run, against the 500 golden bars: 499 rows compared, 0 mismatches, PASS (`docs/mt5_parity_compare.txt`). Close, EMA, ATR, Supertrend ATR, Supertrend line, direction, flip, signal, stop and target all agree to the 6 decimals logged. The 500th row (the last bar of the file) is never a closed bar inside the tester, so the EA does not log it.
- Trades: both runs open 506 trades, as the Python reference does. Entries match on side and bar for 506 of 506. Exit reasons match for 502 of 506 (1 minute OHLC) and 501 of 506 (open prices). The exit falls in the same bar for 460 of 506 in both runs. The rest are mostly one bar apart (17 flip exits and a few stop exits, a bar boundary convention) and four to five target-versus-stop swaps (4 in the 1 minute OHLC run, 5 in open prices) where the intrabar path differs (`docs/mt5_trade_compare_*.txt`, `tools/compare_mt5_trades.py`).
- Money results differ from the Python reference (net R -2.82, profit factor 0.99, max drawdown 29.53% on the R curve). The MT5 runs use real position sizes in lots, a fixed 0.8 pip spread, MT5's own stop and target fills and compounded equity, so the net profit, the profit factor and the drawdown are not expected to be equal. All three are near break-even or negative. Read this as a conversion check, not as a case for trading the rules.

Limits: one custom symbol built from the Oanda practice-API file, not a broker's feed. "History quality" is low because the ticks are generated from H1 bars. Slippage is not modelled in MT5. The tester did not use real ticks. TradingView and MT5 results on different data are not comparable.

## TradingView compile and Strategy Tester

The Pine v6 file `pine/SupertrendEMAStrategy.pine` compiles in Pine v6 on TradingView (no errors/warnings), on OANDA:EURUSD, 1 hour. It is saved as a private script.

![TradingView chart](docs/screenshots/05_tradingview_chart.png)

TradingView Strategy Tester, OANDA:EURUSD 1h, 2025-01-01 to 2026-12-09, 10,000 USD:

| Metric | TradingView Strategy Tester |
| --- | --- |
| Closed trades | 147 |
| Profitable | 27.21% (40 of 147) |
| Profit factor | 0.674 |
| Max drawdown | 3,482.23 USD (34.82%) |
| Total PnL | −3,079.58 USD (−30.80%) |

![TradingView Strategy Tester](docs/screenshots/06_tradingview_strategy_tester.png)

These numbers differ from the Python reference (data 2019-01-01 to 2024-11-29, from the Oanda practice API, mid prices, fixed cost per fill, R-based equity). The TradingView run uses a different data window and feed, TradingView's own fill model, and money-based PnL instead of R. The two are not meant to be compared trade for trade. Neither is a profit claim.

## Assumptions and limitations

The Pine file compiles in Pine v6 on TradingView (no errors/warnings) and was saved as a private script. The MQL5 files compile in MetaEditor (0 errors, 0 warnings) and ran in the MT5 Strategy Tester on one custom symbol. That is a conversion check on this data, not a validation on a broker's feed or on live ticks.

Python numbers are not TradingView or MT5 numbers. Spread and slippage are fixed. Prices are mid. Equity is updated in R at 1% per trade. There is no swap. There is no optimisation. The static scripts are text checks, not compilers. The EA has not been run on a live or demo account.

## In-sample vs out-of-sample

A trade is in-sample when the signal bar's close time is before 2023-01-01 00:00 UTC, and out-of-sample otherwise. One parameter set. Nothing was changed after the out-of-sample window. Out-of-sample drawdown is rebuilt from out-of-sample trades only, starting again at 10,000.

| | All | IS | OOS |
| --- | --- | --- | --- |
| Net R | -2.82 | -10.70 | 7.87 |
| Trades | 506 | 337 | 169 |
| Win rate | 34.8% | 33.8% | 36.7% |
| Profit factor | 0.99 | 0.95 | 1.07 |
| Max drawdown | 29.53% | 27.83% | 22.59% |
| Final equity | 9241.69 | 8694.02 | 10629.94 |

The reference closed 506 trades (337 with an entry before the split, 169 after). Net R is -2.82 on the full sample, -10.70 in-sample and 7.87 out-of-sample. Win rate is 34.8% overall (33.8% in-sample, 36.7% out-of-sample). Profit factor is 0.99 / 0.95 / 1.07. Max drawdown is 29.53% / 27.83% / 22.59%. Out-of-sample net R is not below the in-sample figure on this single split. That is one window, not a search, and the parameters were not changed after it. Full-sample net R is negative after the fixed cost. Read that as the costed reference result, not as a case for trading the rules. Exits on the full sample: stop 316, target 173, flip 17, end of data 0.

## Disclaimer

This is a coding showcase of a Pine Script strategy converted to an MT5 Expert Advisor, with a Python reference backtest. It does not guarantee profit, maximum drawdown, or success in any funded-account evaluation. The Python reference results are not TradingView Strategy Tester results, not MetaTrader 5 Strategy Tester results and not live results.

## License / reuse

Source is for Ugo's portfolio and client conversations. It is not a licence to republish the strategy as a market product without his say-so.

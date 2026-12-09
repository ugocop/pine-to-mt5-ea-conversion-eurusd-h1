# Conversion map

Pine v6 reference pseudo-code for `ta.ema`, `ta.rma`, `ta.atr` and `ta.supertrend` matches the formulas in the strategy rules (EMA seeded with the first close, RMA seeded with the SMA of the first length, ATR as that RMA of true range, Supertrend with `nz(na) = 0` and comparisons against `na` false). Nothing in the reference had to be changed to follow the Pine page.

## PORT blocks

| PORT block | Pine | MQL5 | Python |
| --- | --- | --- | --- |
| true_range | `ta.atr` call (true range is inside it) | `TrueRange` in `Indicators.mqh` | `indicators.true_range` |
| rma | `ta.atr` call (Wilder RMA is inside it) | `RmaUpdate` in `Indicators.mqh` | `indicators.rma` |
| ema | `ta.ema` | `EmaUpdate` in `Indicators.mqh` | `indicators.ema` |
| supertrend | `ta.supertrend` | `SupertrendUpdate` in `Indicators.mqh` | `supertrend.supertrend` |
| flip | `flip_up` / `flip_down` | `FlipDirection` in `Signals.mqh` | `strategy.flip_from_direction` |
| signal | long/short signal assignment | `SignalFromFlip` in `Signals.mqh` | `strategy.status_for_flip` |
| sl_tp | stop and target from close and ATR | `StopTarget` in `Signals.mqh` | `strategy.sl_tp_for_signal` |
| sizing | `qty = math.floor(...)` | `LotsForRisk` in `Sizing.mqh` | `engine.update_equity` (the reference accounts in R, not lots) |
| flip_exit | `strategy.close` | `CloseOurPosition` in `Execution.mqh` | `engine.run_backtest` flip close |
| entry | `strategy.entry` / `strategy.exit` | `SendEntry` in `Execution.mqh` | `engine.run_backtest` open |

## Platform differences

| Topic | Pine / TradingView | MQL5 / MetaTrader 5 | Python reference |
| --- | --- | --- | --- |
| ATR | `ta.atr` is a Wilder RMA of true range | `iATR` is a simple average of true range, so it is not called. RMA is written out | Same Wilder loop as Pine |
| Supertrend | `ta.supertrend` | No built-in. The documented algorithm is written out. Direction −1 is up-trend | Same algorithm |
| EMA seed | First value is the source | Same seed, written out. Not an SMA-seeded moving average | Same seed |
| Fill | `process_orders_on_close`: the signal bar's close | Market order on the first tick of the next bar (Ask for a buy, Bid for a sell) | Signal-bar close, then the fixed cost |
| Stop and target | From the signal-bar close and ATR, passed to `strategy.exit` | Absolute prices from that same close and ATR. Not recomputed from the fill | Same prices, then cost on the exit |
| Costs | `slippage=5` ticks (0.5 pip on a 5-digit EURUSD chart). Stop and limit fills in the emulator may not add the same slippage | Real spread and slippage at the broker. The set file does not model them | Half the spread plus slippage on every fill, including stop and target |
| Size | Units from equity, risk % and the ATR distance | Lots from equity, tick value and the volume step, clamped to min/max. Below the minimum lot the entry is skipped | Equity compounds in R. It is not expected to match lots to the cent |
| Intrabar path | If stop and target are both touched: open closer to the high goes open → high → low → close, otherwise (including a tie) open → low → high → close | The tester uses real ticks (or the selected model). Open-prices-only does not reproduce this path | The TradingView path, stated in the report |
| History | The chart's whole series | `OnInit` copies `InpHistoryBars` closed bars and returns `INIT_FAILED` if fewer than `InpWarmupBars + 2` are available | The CSV from the first bar. Warm-up is 1000 bars |
| Stops level | No broker stops check | If the normalised stop or target violates `SYMBOL_TRADE_STOPS_LEVEL` or the freeze level, the entry is skipped and logged `skip: stops invalid` | No equivalent. The reference always fills |
| Account | One position (`pyramiding=0`) | Hedging: one position per symbol and magic. Netting: the symbol can hold only one position, so a position with another magic is not managed here | One position |

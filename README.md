# Paper Trading Simulator

A Streamlit app for practicing trading with fake money against real market
data from Yahoo Finance (via [`yfinance`](https://pypi.org/project/yfinance/)).

## Features

- **Ticker search** - type any symbol (e.g. `AAPL`, `TSLA`, `MSFT`); it's
  validated against Yahoo Finance before you can trade it.
- **Live candlestick chart** - OHLCV candles + volume, with selectable
  range/interval presets (1 day @ 1m up to 5 years @ 1wk).
- **Buy / Sell orders** - market orders executed at the latest available
  price, with position sizing by share quantity.
- **Stop-Loss / Take-Profit** - attach optional SL/TP levels to a buy order.
  They're drawn on the chart and checked automatically on every rerun
  (and on each auto-refresh tick) - a hit auto-closes the position and logs
  the trade.
- **Account tracking** - cash, holdings value, equity, realized P&L,
  unrealized P&L, all updated against live prices.
- **Trade log** - every fill (manual or auto SL/TP) with timestamp, side,
  qty, price, realized P&L and reason; win rate + totals; exportable as CSV.

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # macOS/Linux

pip install -r requirements.txt
streamlit run app.py
```

## Notes

- Long-only: this simulator doesn't model short selling or margin.
- One net position per ticker (buys average into the position; SL/TP apply
  to the whole position, not individual lots).
- Prices come from Yahoo Finance and are typically delayed by ~15 minutes
  during market hours - this is a learning tool, not a live trading system.
- Portfolio state lives in the Streamlit session only; refreshing the
  browser tab keeps it, but it resets when the server process restarts.

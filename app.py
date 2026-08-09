"""
Paper Trading Simulator
------------------------
A Streamlit app for practicing trading with fake money against real,
live-ish market data pulled from Yahoo Finance (via yfinance).

Run with:  streamlit run app.py
"""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots
from streamlit_autorefresh import st_autorefresh

from data_feed import CHART_PRESETS, get_company_name, get_history, get_prices, validate_ticker
from portfolio import InsufficientFundsError, InsufficientSharesError, Portfolio

# Financial-chart convention: green = up/bullish, red = down/bearish.
COLOR_UP = "#26A69A"
COLOR_DOWN = "#EF5350"
COLOR_ENTRY = "#9E9E9E"
COLOR_STOP = "#EF5350"
COLOR_TARGET = "#26A69A"

st.set_page_config(page_title="Paper Trading Simulator", page_icon="📈", layout="wide")

# ---------------------------------------------------------------------------
# Session state
# ---------------------------------------------------------------------------
if "portfolio" not in st.session_state:
    st.session_state.portfolio = Portfolio(starting_cash=100_000.0)
if "ticker" not in st.session_state:
    st.session_state.ticker = "AAPL"

portfolio: Portfolio = st.session_state.portfolio


def fmt_money(x: float) -> str:
    sign = "-" if x < 0 else ""
    return f"{sign}${abs(x):,.2f}"


def fmt_pct(x: float) -> str:
    sign = "+" if x >= 0 else ""
    return f"{sign}{x:.2f}%"


# ---------------------------------------------------------------------------
# Sidebar - account controls, ticker search, order entry
# ---------------------------------------------------------------------------
with st.sidebar:
    st.title("📈 Paper Trading")

    with st.expander("⚙️ Account", expanded=False):
        new_start = st.number_input(
            "Starting balance ($)", min_value=1_000.0, max_value=10_000_000.0,
            value=float(portfolio.starting_cash), step=1_000.0,
        )
        if st.button("Reset portfolio", use_container_width=True):
            st.session_state.portfolio = Portfolio(starting_cash=new_start)
            st.rerun()

    st.subheader("Ticker")
    ticker_input = st.text_input("Symbol", value=st.session_state.ticker).strip().upper()

    ticker_valid = validate_ticker(ticker_input) if ticker_input else False
    if ticker_input and not ticker_valid:
        st.error(f"'{ticker_input}' not found on Yahoo Finance.")
    elif ticker_input:
        st.session_state.ticker = ticker_input
        st.caption(get_company_name(ticker_input))

    preset_label = st.selectbox("Chart range", list(CHART_PRESETS.keys()), index=3)
    period, interval = CHART_PRESETS[preset_label]

    st.divider()
    auto_refresh = st.toggle("Auto-refresh", value=False, help="Also re-checks Stop-Loss / Take-Profit triggers.")
    refresh_secs = st.slider("Refresh every (sec)", 10, 60, 20, disabled=not auto_refresh)
    if auto_refresh:
        st_autorefresh(interval=refresh_secs * 1000, key="autorefresh")

    st.divider()
    st.subheader("Place order")

    active_ticker = st.session_state.ticker if ticker_valid else None
    current_price = None
    if active_ticker:
        prices_now = get_prices([active_ticker])
        current_price = prices_now.get(active_ticker)

    if current_price:
        st.metric(f"{active_ticker} last price", fmt_money(current_price))

        side = st.radio("Side", ["Buy", "Sell"], horizontal=True)
        max_qty = portfolio.positions.get(active_ticker)
        qty = st.number_input("Quantity (shares)", min_value=1, value=10, step=1)

        col_sl, col_tp = st.columns(2)
        with col_sl:
            use_sl = st.checkbox("Stop-Loss")
            sl_price = st.number_input(
                "SL price", min_value=0.0, value=round(current_price * 0.95, 2),
                step=0.5, disabled=not use_sl, label_visibility="collapsed" if use_sl else "visible",
            )
        with col_tp:
            use_tp = st.checkbox("Take-Profit")
            tp_price = st.number_input(
                "TP price", min_value=0.0, value=round(current_price * 1.05, 2),
                step=0.5, disabled=not use_tp, label_visibility="collapsed" if use_tp else "visible",
            )

        if st.button(f"{side} {qty} {active_ticker}", type="primary", use_container_width=True):
            try:
                if side == "Buy":
                    portfolio.buy(
                        active_ticker, qty, current_price,
                        stop_loss=sl_price if use_sl else None,
                        take_profit=tp_price if use_tp else None,
                    )
                    st.success(f"Bought {qty} {active_ticker} @ {fmt_money(current_price)}")
                else:
                    portfolio.sell(active_ticker, qty, current_price)
                    st.success(f"Sold {qty} {active_ticker} @ {fmt_money(current_price)}")
                st.rerun()
            except (InsufficientFundsError, InsufficientSharesError) as e:
                st.error(str(e))
    else:
        st.info("Enter a valid ticker above to trade.")

# ---------------------------------------------------------------------------
# Live prices for every open position (+ the currently viewed ticker)
# ---------------------------------------------------------------------------
watch_list = set(portfolio.positions.keys())
if st.session_state.ticker:
    watch_list.add(st.session_state.ticker)
price_lookup = get_prices(sorted(watch_list))

triggered = portfolio.check_brackets(price_lookup)
for t in triggered:
    st.toast(f"🔔 {t['kind']} hit on {t['ticker']} @ {fmt_money(t['price'])} - position closed.", icon="⚠️")

# ---------------------------------------------------------------------------
# Account summary
# ---------------------------------------------------------------------------
st.title("Paper Trading Simulator")

equity = portfolio.equity(price_lookup)
total_pnl = equity - portfolio.starting_cash
total_pnl_pct = (total_pnl / portfolio.starting_cash) * 100 if portfolio.starting_cash else 0.0

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Cash", fmt_money(portfolio.cash))
c2.metric("Holdings Value", fmt_money(portfolio.holdings_value(price_lookup)))
c3.metric("Equity", fmt_money(equity), fmt_pct(total_pnl_pct))
c4.metric("Realized P&L", fmt_money(portfolio.realized_pnl()))
c5.metric("Unrealized P&L", fmt_money(portfolio.unrealized_pnl(price_lookup)))

st.divider()

# ---------------------------------------------------------------------------
# Chart
# ---------------------------------------------------------------------------
chart_col, positions_col = st.columns([2, 1])

with chart_col:
    st.subheader(f"{st.session_state.ticker} - {preset_label}")
    if ticker_valid:
        df = get_history(st.session_state.ticker, period, interval)
        if df.empty:
            st.warning("No chart data returned for this range/interval combo. Try another preset.")
        else:
            fig = make_subplots(
                rows=2, cols=1, shared_xaxes=True, row_heights=[0.75, 0.25],
                vertical_spacing=0.03,
            )
            fig.add_trace(
                go.Candlestick(
                    x=df["Time"], open=df["Open"], high=df["High"], low=df["Low"], close=df["Close"],
                    increasing_line_color=COLOR_UP, decreasing_line_color=COLOR_DOWN,
                    increasing_fillcolor=COLOR_UP, decreasing_fillcolor=COLOR_DOWN,
                    name=st.session_state.ticker, showlegend=False,
                ),
                row=1, col=1,
            )
            vol_colors = [COLOR_UP if c >= o else COLOR_DOWN for o, c in zip(df["Open"], df["Close"])]
            fig.add_trace(
                go.Bar(x=df["Time"], y=df["Volume"], marker_color=vol_colors, opacity=0.5,
                       name="Volume", showlegend=False),
                row=2, col=1,
            )

            pos = portfolio.positions.get(st.session_state.ticker)
            if pos:
                fig.add_hline(y=pos.avg_price, line_dash="dot", line_color=COLOR_ENTRY,
                               annotation_text=f"Entry {fmt_money(pos.avg_price)}",
                               annotation_position="top left", row=1, col=1)
                if pos.stop_loss:
                    fig.add_hline(y=pos.stop_loss, line_dash="dash", line_color=COLOR_STOP,
                                  annotation_text=f"SL {fmt_money(pos.stop_loss)}",
                                  annotation_position="bottom left", row=1, col=1)
                if pos.take_profit:
                    fig.add_hline(y=pos.take_profit, line_dash="dash", line_color=COLOR_TARGET,
                                  annotation_text=f"TP {fmt_money(pos.take_profit)}",
                                  annotation_position="top left", row=1, col=1)

            fig.update_layout(
                height=520, margin=dict(l=10, r=10, t=10, b=10),
                xaxis_rangeslider_visible=False, template="plotly_white",
                hovermode="x unified",
            )
            fig.update_yaxes(title_text="Price", row=1, col=1)
            fig.update_yaxes(title_text="Volume", row=2, col=1)
            st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("Enter a valid ticker in the sidebar to see its chart.")

# ---------------------------------------------------------------------------
# Open positions
# ---------------------------------------------------------------------------
with positions_col:
    st.subheader("Open Positions")
    if not portfolio.positions:
        st.caption("No open positions.")
    else:
        rows = []
        for t, pos in portfolio.positions.items():
            price = price_lookup.get(t, pos.avg_price)
            mkt_value = price * pos.qty
            unreal = (price - pos.avg_price) * pos.qty
            unreal_pct = (price / pos.avg_price - 1) * 100 if pos.avg_price else 0.0
            rows.append({
                "Ticker": t,
                "Qty": pos.qty,
                "Avg Cost": pos.avg_price,
                "Last": price,
                "Mkt Value": mkt_value,
                "Unrealized P&L": unreal,
                "P&L %": unreal_pct,
                "Stop-Loss": pos.stop_loss,
                "Take-Profit": pos.take_profit,
            })
        pos_df = pd.DataFrame(rows)
        st.dataframe(
            pos_df.style.format({
                "Avg Cost": "${:,.2f}", "Last": "${:,.2f}", "Mkt Value": "${:,.2f}",
                "Unrealized P&L": "${:,.2f}", "P&L %": "{:+.2f}%",
                "Stop-Loss": "${:,.2f}", "Take-Profit": "${:,.2f}",
            }, na_rep="-").map(
                lambda v: f"color: {COLOR_UP if v >= 0 else COLOR_DOWN}",
                subset=["Unrealized P&L", "P&L %"],
            ),
            use_container_width=True, hide_index=True,
        )

        with st.expander("Close a position"):
            close_ticker = st.selectbox("Position", list(portfolio.positions.keys()))
            close_pos = portfolio.positions[close_ticker]
            close_qty = st.number_input(
                "Shares to close", min_value=1, max_value=close_pos.qty, value=close_pos.qty, step=1,
            )
            if st.button("Close position", use_container_width=True):
                price = price_lookup.get(close_ticker)
                if price is None:
                    st.error("No live price available right now - try again in a moment.")
                else:
                    realized = portfolio.sell(close_ticker, close_qty, price)
                    st.success(f"Closed {close_qty} {close_ticker} @ {fmt_money(price)} "
                               f"(realized P&L {fmt_money(realized)})")
                    st.rerun()

# ---------------------------------------------------------------------------
# Trade log
# ---------------------------------------------------------------------------
st.divider()
st.subheader("Trade Log")

if not portfolio.trade_log:
    st.caption("No trades yet - place an order from the sidebar to get started.")
else:
    log_df = pd.DataFrame(portfolio.trade_log).sort_values("Timestamp", ascending=False)

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total Trades", len(log_df))
    closed = log_df["Realized P&L"].dropna()
    win_rate = portfolio.win_rate()
    m2.metric("Closed Trades", len(closed))
    m3.metric("Win Rate", f"{win_rate * 100:.1f}%" if win_rate is not None else "-")
    m4.metric("Total Realized P&L", fmt_money(portfolio.realized_pnl()))

    st.dataframe(
        log_df.style.format({
            "Timestamp": lambda t: t.strftime("%Y-%m-%d %H:%M:%S"),
            "Price": "${:,.2f}", "Value": "${:,.2f}", "Cash After": "${:,.2f}",
            "Realized P&L": "${:,.2f}",
        }, na_rep="-").map(
            lambda v: f"color: {COLOR_UP if v >= 0 else COLOR_DOWN}" if pd.notnull(v) else "",
            subset=["Realized P&L"],
        ),
        use_container_width=True, hide_index=True,
    )

    csv = log_df.to_csv(index=False).encode("utf-8")
    st.download_button("Download trade log (CSV)", csv, "trade_log.csv", "text/csv")

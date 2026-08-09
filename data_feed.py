"""
Thin wrapper around yfinance so the rest of the app never talks to the
network directly. Everything here is cached with a short TTL - long enough
to avoid hammering Yahoo Finance on every Streamlit rerun, short enough that
the app still feels "live".
"""
from __future__ import annotations

import os
import shutil
import tempfile


def _ensure_ascii_ca_bundle() -> None:
    """
    yfinance's HTTP backend (curl_cffi) fails to load the certifi CA bundle
    when its file path contains non-ASCII characters - which happens on
    Windows whenever the project sits under a localized folder name (e.g. a
    Hebrew/Cyrillic/CJK "Desktop" via OneDrive). Detect that case and point
    the standard SSL env vars at an ASCII-safe copy in the system temp dir.
    """
    try:
        import certifi

        src = certifi.where()
        src.encode("ascii")
        return  # path is already safe, nothing to do
    except UnicodeEncodeError:
        pass
    except Exception:
        return

    try:
        dest = os.path.join(tempfile.gettempdir(), "paper_trading_sim_cacert.pem")
        if not os.path.exists(dest):
            shutil.copyfile(certifi.where(), dest)
        os.environ.setdefault("CURL_CA_BUNDLE", dest)
        os.environ.setdefault("SSL_CERT_FILE", dest)
    except Exception:
        pass  # best-effort; if this fails, network calls will surface their own error


_ensure_ascii_ca_bundle()

import pandas as pd
import streamlit as st
import yfinance as yf

# Curated (period, interval) presets. yfinance rejects a lot of combos
# (e.g. 1-minute bars over a year), so we only expose ones that are valid.
CHART_PRESETS: dict[str, tuple[str, str]] = {
    "1 Day (1m)": ("1d", "1m"),
    "5 Days (15m)": ("5d", "15m"),
    "1 Month (1h)": ("1mo", "1h"),
    "3 Months (1d)": ("3mo", "1d"),
    "6 Months (1d)": ("6mo", "1d"),
    "1 Year (1d)": ("1y", "1d"),
    "5 Years (1wk)": ("5y", "1wk"),
}


@st.cache_data(ttl=60, show_spinner=False)
def get_history(ticker: str, period: str, interval: str) -> pd.DataFrame:
    """OHLCV candles for the chart."""
    df = yf.Ticker(ticker).history(period=period, interval=interval)
    if df is None or df.empty:
        return pd.DataFrame()
    df = df.reset_index()
    # yfinance names the datetime column "Date" for daily bars and
    # "Datetime" for intraday bars - normalize to "Time".
    time_col = "Datetime" if "Datetime" in df.columns else "Date"
    df = df.rename(columns={time_col: "Time"})
    return df


@st.cache_data(ttl=15, show_spinner=False)
def get_current_price(ticker: str) -> float | None:
    """Best-effort last traded price, with a couple of fallbacks."""
    try:
        fast_info = yf.Ticker(ticker).fast_info
        price = fast_info.get("last_price") or fast_info.get("lastPrice")
        if price:
            return float(price)
    except Exception:
        pass

    try:
        df = yf.Ticker(ticker).history(period="1d", interval="1m")
        if not df.empty:
            return float(df["Close"].iloc[-1])
    except Exception:
        pass

    try:
        df = yf.Ticker(ticker).history(period="5d")
        if not df.empty:
            return float(df["Close"].iloc[-1])
    except Exception:
        pass

    return None


@st.cache_data(ttl=3600, show_spinner=False)
def validate_ticker(ticker: str) -> bool:
    if not ticker:
        return False
    try:
        df = yf.Ticker(ticker).history(period="5d")
        return not df.empty
    except Exception:
        return False


@st.cache_data(ttl=3600, show_spinner=False)
def get_company_name(ticker: str) -> str:
    try:
        info = yf.Ticker(ticker).get_info()
        name = info.get("shortName") or info.get("longName")
        if name:
            return name
    except Exception:
        pass
    return ticker


def get_prices(tickers: list[str]) -> dict[str, float]:
    """Current price for a batch of tickers, skipping any that fail."""
    prices: dict[str, float] = {}
    for t in tickers:
        price = get_current_price(t)
        if price is not None:
            prices[t] = price
    return prices

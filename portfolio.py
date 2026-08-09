"""
Core paper-trading engine: cash, positions, orders, and the trade log.
Pure Python / no Streamlit or network calls - kept separate so it's easy to
reason about (and unit test) independently of the UI.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Position:
    ticker: str
    qty: int
    avg_price: float
    stop_loss: float | None = None
    take_profit: float | None = None


class InsufficientFundsError(Exception):
    pass


class InsufficientSharesError(Exception):
    pass


class Portfolio:
    def __init__(self, starting_cash: float = 100_000.0):
        self.starting_cash = starting_cash
        self.cash = starting_cash
        self.positions: dict[str, Position] = {}
        self.trade_log: list[dict] = []

    # -- orders ----------------------------------------------------------

    def buy(
        self,
        ticker: str,
        qty: int,
        price: float,
        stop_loss: float | None = None,
        take_profit: float | None = None,
        reason: str = "Manual",
    ) -> None:
        if qty <= 0:
            raise ValueError("Quantity must be positive.")
        cost = qty * price
        if cost > self.cash + 1e-6:
            raise InsufficientFundsError(
                f"Insufficient cash: order needs ${cost:,.2f}, available ${self.cash:,.2f}."
            )

        pos = self.positions.get(ticker)
        if pos is None:
            self.positions[ticker] = Position(
                ticker=ticker,
                qty=qty,
                avg_price=price,
                stop_loss=stop_loss,
                take_profit=take_profit,
            )
        else:
            total_qty = pos.qty + qty
            pos.avg_price = (pos.avg_price * pos.qty + price * qty) / total_qty
            pos.qty = total_qty
            if stop_loss is not None:
                pos.stop_loss = stop_loss
            if take_profit is not None:
                pos.take_profit = take_profit

        self.cash -= cost
        self._log(ticker, "BUY", qty, price, realized_pnl=None, reason=reason)

    def sell(self, ticker: str, qty: int, price: float, reason: str = "Manual") -> float:
        pos = self.positions.get(ticker)
        if pos is None or qty <= 0 or qty > pos.qty:
            held = pos.qty if pos else 0
            raise InsufficientSharesError(
                f"Cannot sell {qty} shares of {ticker}: only {held} held."
            )

        proceeds = qty * price
        realized = (price - pos.avg_price) * qty
        pos.qty -= qty
        self.cash += proceeds
        if pos.qty == 0:
            del self.positions[ticker]

        self._log(ticker, "SELL", qty, price, realized_pnl=realized, reason=reason)
        return realized

    def update_brackets(self, ticker: str, stop_loss: float | None, take_profit: float | None) -> None:
        pos = self.positions.get(ticker)
        if pos is None:
            raise ValueError(f"No open position in {ticker}.")
        pos.stop_loss = stop_loss
        pos.take_profit = take_profit

    def check_brackets(self, price_lookup: dict[str, float]) -> list[dict]:
        """Auto-close any position whose current price has hit its SL or TP.
        Returns a list of {ticker, kind, price} for whatever fired, so the UI
        can surface a notification."""
        triggered = []
        for ticker in list(self.positions.keys()):
            pos = self.positions[ticker]
            price = price_lookup.get(ticker)
            if price is None:
                continue
            if pos.stop_loss is not None and price <= pos.stop_loss:
                self.sell(ticker, pos.qty, price, reason="Auto: Stop-Loss")
                triggered.append({"ticker": ticker, "kind": "Stop-Loss", "price": price})
            elif pos.take_profit is not None and price >= pos.take_profit:
                self.sell(ticker, pos.qty, price, reason="Auto: Take-Profit")
                triggered.append({"ticker": ticker, "kind": "Take-Profit", "price": price})
        return triggered

    # -- valuation ---------------------------------------------------------

    def holdings_value(self, price_lookup: dict[str, float]) -> float:
        return sum(
            pos.qty * price_lookup.get(t, pos.avg_price) for t, pos in self.positions.items()
        )

    def equity(self, price_lookup: dict[str, float]) -> float:
        return self.cash + self.holdings_value(price_lookup)

    def unrealized_pnl(self, price_lookup: dict[str, float]) -> float:
        total = 0.0
        for t, pos in self.positions.items():
            price = price_lookup.get(t, pos.avg_price)
            total += (price - pos.avg_price) * pos.qty
        return total

    def realized_pnl(self) -> float:
        return sum(r["Realized P&L"] for r in self.trade_log if r["Realized P&L"] is not None)

    def win_rate(self) -> float | None:
        closed = [r["Realized P&L"] for r in self.trade_log if r["Realized P&L"] is not None]
        if not closed:
            return None
        wins = sum(1 for p in closed if p > 0)
        return wins / len(closed)

    # -- internal ------------------------------------------------------

    def _log(self, ticker, side, qty, price, realized_pnl, reason) -> None:
        self.trade_log.append(
            {
                "Timestamp": datetime.now(),
                "Ticker": ticker,
                "Side": side,
                "Qty": qty,
                "Price": price,
                "Value": qty * price,
                "Realized P&L": realized_pnl,
                "Cash After": self.cash,
                "Reason": reason,
            }
        )

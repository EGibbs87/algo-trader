"""
In-memory portfolio state: cash, positions, P&L tracking.
Used by both the paper trader (live) and backtester (simulated).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from config import settings


@dataclass
class Position:
    symbol: str
    qty: float
    avg_cost: float          # average fill price
    opened_at: datetime = field(default_factory=datetime.utcnow)
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None

    @property
    def cost_basis(self) -> float:
        return self.qty * self.avg_cost

    def unrealised_pnl(self, current_price: float) -> float:
        return (current_price - self.avg_cost) * self.qty

    def unrealised_pct(self, current_price: float) -> float:
        if self.avg_cost == 0:
            return 0.0
        return (current_price - self.avg_cost) / self.avg_cost

    def should_stop_loss(self, current_price: float) -> bool:
        return self.stop_loss is not None and current_price <= self.stop_loss

    def should_take_profit(self, current_price: float) -> bool:
        return self.take_profit is not None and current_price >= self.take_profit


@dataclass
class Trade:
    symbol: str
    side: str                # 'BUY' or 'SELL'
    qty: float
    price: float
    timestamp: datetime
    strategy: str = ''
    pnl: float = 0.0         # realised P&L (for closing trades)


class Portfolio:
    """
    Tracks cash, open positions, and trade history.
    Thread-safe for the single-threaded scheduler; add locks if you go async.
    """

    def __init__(self, initial_capital: float | None = None) -> None:
        self.initial_capital = initial_capital or settings.initial_capital
        self.cash: float = self.initial_capital
        self.positions: dict[str, Position] = {}
        self.trades: list[Trade] = []

    # -- Queries ---------------------------------------------------------------

    def equity(self, prices: dict[str, float]) -> float:
        """Total equity = cash + market value of all open positions."""
        mkt_value = sum(
            pos.qty * prices.get(sym, pos.avg_cost)
            for sym, pos in self.positions.items()
        )
        return self.cash + mkt_value

    def position_value(self, symbol: str, current_price: float) -> float:
        pos = self.positions.get(symbol)
        return pos.qty * current_price if pos else 0.0

    def max_buy_qty(self, symbol: str, price: float, equity: float) -> float:
        """Max shares to buy given position-size cap."""
        max_dollars = equity * settings.max_position_pct
        current_value = self.position_value(symbol, price)
        available_dollars = min(max_dollars - current_value, self.cash)
        return max(0.0, available_dollars / price) if price > 0 else 0.0

    def is_invested(self, symbol: str) -> bool:
        return symbol in self.positions and self.positions[symbol].qty > 0

    # -- Mutations -------------------------------------------------------------

    def open_position(
        self,
        symbol: str,
        qty: float,
        price: float,
        timestamp: datetime,
        strategy: str = '',
        stop_loss_pct: float | None = None,
        take_profit_pct: float | None = None,
    ) -> None:
        if qty <= 0 or price <= 0:
            return
        cost = qty * price
        if cost > self.cash:
            qty = self.cash / price      # partial fill
            cost = qty * price

        self.cash -= cost

        if symbol in self.positions:
            # Average down/up
            pos = self.positions[symbol]
            total_qty = pos.qty + qty
            pos.avg_cost = (pos.cost_basis + cost) / total_qty
            pos.qty = total_qty
        else:
            sl = price * (1 - (stop_loss_pct or settings.stop_loss_pct))
            tp = price * (1 + (take_profit_pct or settings.take_profit_pct))
            self.positions[symbol] = Position(
                symbol=symbol,
                qty=qty,
                avg_cost=price,
                opened_at=timestamp,
                stop_loss=sl,
                take_profit=tp,
            )

        self.trades.append(Trade(symbol, 'BUY', qty, price, timestamp, strategy))

    def close_position(
        self,
        symbol: str,
        price: float,
        timestamp: datetime,
        strategy: str = '',
        reason: str = '',
    ) -> float:
        """Close entire position. Returns realised P&L."""
        pos = self.positions.pop(symbol, None)
        if pos is None:
            return 0.0

        proceeds = pos.qty * price
        self.cash += proceeds
        pnl = (price - pos.avg_cost) * pos.qty
        self.trades.append(Trade(symbol, 'SELL', pos.qty, price, timestamp, strategy, pnl))
        return pnl

    # -- Reporting helpers -----------------------------------------------------

    def summary(self, prices: dict[str, float]) -> dict:
        eq = self.equity(prices)
        total_pnl = eq - self.initial_capital
        return {
            'cash': self.cash,
            'equity': eq,
            'total_pnl': total_pnl,
            'total_pnl_pct': total_pnl / self.initial_capital * 100,
            'open_positions': len(self.positions),
            'total_trades': len(self.trades),
        }

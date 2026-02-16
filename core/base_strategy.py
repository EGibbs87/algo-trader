"""
Abstract base class that every strategy module must implement.

Hot-swapping works by replacing the strategy instance on the TradingEngine
at runtime via engine.set_strategy(new_strategy_instance).  No restart needed.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

import pandas as pd


class SignalType(Enum):
    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"


@dataclass
class Signal:
    symbol: str
    signal_type: SignalType
    strength: float          # 0.0 (weak) → 1.0 (strong)
    price: float             # reference price at signal time
    reason: str              # human-readable explanation
    metadata: dict[str, Any] = field(default_factory=dict)

    def __str__(self) -> str:
        return (
            f"[{self.signal_type.value}] {self.symbol} "
            f"@ ${self.price:.2f}  strength={self.strength:.2f}  "
            f"reason='{self.reason}'"
        )


class BaseStrategy(ABC):
    """
    Contract every strategy must fulfil.

    Subclasses should override:
        name          – display name
        description   – one-line summary
        default_params() – parameter defaults
        generate_signals() – core logic
    """

    name: str = "BaseStrategy"
    description: str = "No description."

    def __init__(self, params: dict[str, Any] | None = None) -> None:
        self.params: dict[str, Any] = {**self.default_params(), **(params or {})}

    # ── Required interface ────────────────────────────────────────────────────

    @abstractmethod
    def default_params(self) -> dict[str, Any]:
        """Return a dict of parameter names → default values."""
        return {}

    @abstractmethod
    def generate_signals(self, symbol: str, data: pd.DataFrame) -> Signal:
        """
        Analyse OHLCV data and return a Signal.

        Parameters
        ----------
        symbol : str
            Ticker symbol, e.g. 'AAPL'
        data : pd.DataFrame
            Columns: open, high, low, close, volume
            Index:   DatetimeIndex (UTC), newest row last

        Returns
        -------
        Signal
        """

    # ── Optional hooks ────────────────────────────────────────────────────────

    def on_trade_executed(self, symbol: str, signal: Signal, filled_price: float) -> None:
        """Called by the engine after a trade fills.  Override if needed."""

    def on_bar(self, symbol: str, data: pd.DataFrame) -> None:
        """Called on every new bar even if no signal is generated."""

    # ── Hot-swap helpers ──────────────────────────────────────────────────────

    def update_params(self, **kwargs: Any) -> None:
        """Modify parameters at runtime without restarting."""
        self.params.update(kwargs)

    def get_params(self) -> dict[str, Any]:
        return dict(self.params)

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(params={self.params})"

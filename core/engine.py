"""
TradingEngine - orchestrates strategy -> signal -> order flow.

Supports hot-swapping strategies at runtime:
    engine.set_strategy(new_strategy)
    engine.add_strategy(another_strategy)    # multi-strategy mode
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Callable

import pandas as pd

from core.base_strategy import BaseStrategy, Signal, SignalType
from core.data_feed import DataFeed
from core.portfolio import Portfolio

logger = logging.getLogger(__name__)


class TradingEngine:
    """
    Single-symbol or multi-symbol engine.

    Modes
    -----
    - Single strategy  : set_strategy(s)  -> uses one strategy for all symbols
    - Multi strategy   : add_strategy(s)  -> each strategy runs on all symbols,
                         signals are aggregated by majority vote / highest strength
    """

    def __init__(
        self,
        portfolio: Portfolio,
        data_feed: DataFeed,
        universe: list[str],
        on_signal: Callable[[Signal], None] | None = None,
    ) -> None:
        self.portfolio = portfolio
        self.data_feed = data_feed
        self.universe = universe
        self._strategies: list[BaseStrategy] = []
        self._on_signal = on_signal  # hook for paper trader / backtester

    # -- Strategy hot-swap -----------------------------------------------------

    def set_strategy(self, strategy: BaseStrategy) -> None:
        """Replace all active strategies with a single strategy."""
        self._strategies = [strategy]
        logger.info('Strategy set to: %s', strategy)

    def add_strategy(self, strategy: BaseStrategy) -> None:
        """Add a strategy to the pool (multi-strategy mode)."""
        self._strategies.append(strategy)
        logger.info('Strategy added: %s (total: %d)', strategy, len(self._strategies))

    def remove_strategy(self, name: str) -> None:
        """Remove a strategy by name."""
        before = len(self._strategies)
        self._strategies = [s for s in self._strategies if s.name != name]
        logger.info('Removed %d strategy/strategies named %r', before - len(self._strategies), name)

    def list_strategies(self) -> list[str]:
        return [repr(s) for s in self._strategies]

    # -- Single bar evaluation -------------------------------------------------

    def evaluate(self, symbol: str, data: pd.DataFrame) -> Signal | None:
        """
        Run all strategies on data and aggregate their signals.
        Returns the winning Signal or None if all strategies say HOLD.
        """
        if not self._strategies:
            logger.warning('No strategies loaded - skipping %s', symbol)
            return None

        signals: list[Signal] = []
        for strategy in self._strategies:
            try:
                sig = strategy.generate_signals(symbol, data)
                signals.append(sig)
                strategy.on_bar(symbol, data)
            except Exception as exc:
                logger.error('Strategy %s raised on %s: %s', strategy.name, symbol, exc, exc_info=True)

        return self._aggregate(signals)

    @staticmethod
    def _aggregate(signals: list[Signal]) -> Signal | None:
        """
        Majority vote with strength weighting.
        Ties favour HOLD.
        """
        if not signals:
            return None

        votes: dict[SignalType, float] = {t: 0.0 for t in SignalType}
        for sig in signals:
            votes[sig.signal_type] += sig.strength

        winner = max(votes, key=lambda t: votes[t])
        if winner == SignalType.HOLD:
            return None

        # Return the strongest individual signal that matches the winner
        matching = [s for s in signals if s.signal_type == winner]
        best = max(matching, key=lambda s: s.strength)
        best.reason = f'[{len(signals)} strategies] ' + best.reason
        return best

    # -- Full universe scan ----------------------------------------------------

    def run_once(self, period: str = '6mo', interval: str = '1d') -> list[Signal]:
        """
        Fetch data for every symbol in universe, evaluate signals, fire callback.
        Called by the scheduler or directly in backtesting.
        """
        fired: list[Signal] = []
        for symbol in self.universe:
            try:
                data = self.data_feed.get_bars(symbol, period=period, interval=interval)
                signal = self.evaluate(symbol, data)
                if signal and signal.signal_type != SignalType.HOLD:
                    logger.info(signal)
                    fired.append(signal)
                    if self._on_signal:
                        self._on_signal(signal)
            except Exception as exc:
                logger.error('run_once failed for %s: %s', symbol, exc)
        return fired

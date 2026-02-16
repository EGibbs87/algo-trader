"""
Market data feed backed by yfinance with optional local CSV caching.

Usage
-----
feed = DataFeed()
df = feed.get_bars("AAPL", period="1y", interval="1d")
earnings = feed.get_earnings_calendar(days_ahead=2)
"""
from __future__ import annotations

import os
import logging
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import yfinance as yf

from config import settings

logger = logging.getLogger(__name__)

_CACHE_DIR = Path(settings.data_cache_dir)
_CACHE_DIR.mkdir(parents=True, exist_ok=True)


class DataFeed:
    """Thin wrapper around yfinance with local CSV caching."""

    # ── OHLCV bars ────────────────────────────────────────────────────────────

    def get_bars(
        self,
        symbol: str,
        period: str = "1y",
        interval: str = "1d",
        use_cache: bool = False,
    ) -> pd.DataFrame:
        """
        Fetch OHLCV bars.

        Parameters
        ----------
        symbol   : ticker, e.g. 'AAPL'
        period   : yfinance period string  ('1d','5d','1mo','3mo','6mo','1y','2y','5y','10y','ytd','max')
        interval : bar size ('1m','5m','15m','30m','60m','90m','1h','1d','5d','1wk','1mo','3mo')
        use_cache: if True, try to load/save a local CSV

        Returns
        -------
        pd.DataFrame with lowercase columns: open, high, low, close, volume
        """
        cache_key = _CACHE_DIR / f"{symbol}_{period}_{interval}.csv"

        if use_cache and cache_key.exists():
            df = pd.read_csv(cache_key, index_col=0, parse_dates=True)
            logger.debug("Loaded %s from cache (%d rows)", symbol, len(df))
            return df

        ticker = yf.Ticker(symbol)
        df = ticker.history(period=period, interval=interval, auto_adjust=True)

        if df.empty:
            raise ValueError(f"No data returned for {symbol!r} ({period}/{interval})")

        df.columns = [c.lower() for c in df.columns]
        df = df[["open", "high", "low", "close", "volume"]].copy()
        df.index.name = "datetime"

        if use_cache:
            df.to_csv(cache_key)
            logger.debug("Cached %s → %s", symbol, cache_key)

        return df

    def get_latest_price(self, symbol: str) -> float:
        """Return the most recent closing price."""
        df = self.get_bars(symbol, period="5d", interval="1d")
        return float(df["close"].iloc[-1])

    # ── Earnings calendar ────────────────────────────────────────────────────

    def get_earnings_calendar(self, days_ahead: int = 2) -> list[str]:
        """
        Return a list of tickers reporting earnings within `days_ahead` days.

        Uses yfinance's calendar endpoint.  Note: yfinance earnings calendars
        are best-effort; validate against a premium source in production.
        """
        today = date.today()
        cutoff = today + timedelta(days=days_ahead)

        # yfinance doesn't expose a bulk earnings calendar directly.
        # We check a default watchlist; supplement with your own universe.
        watchlist = self._default_watchlist()
        upcoming: list[str] = []

        for sym in watchlist:
            try:
                t = yf.Ticker(sym)
                cal = t.calendar
                if cal is None or cal.empty:
                    continue
                # calendar index contains "Earnings Date"
                if "Earnings Date" in cal.index:
                    earn_date = pd.to_datetime(cal.loc["Earnings Date"].iloc[0]).date()
                    if today <= earn_date <= cutoff:
                        upcoming.append(sym)
            except Exception as exc:
                logger.debug("Calendar fetch failed for %s: %s", sym, exc)

        logger.info("Earnings in next %d days: %s", days_ahead, upcoming or "none found")
        return upcoming

    # ── Helpers ──────────────────────────────────────────────────────────────

    @staticmethod
    def _default_watchlist() -> list[str]:
        """S&P 500 top 50 by market cap – extend as needed."""
        return [
            "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "BRK-B",
            "JPM", "UNH", "V", "XOM", "LLY", "AVGO", "JNJ", "MA", "PG", "HD",
            "MRK", "COST", "ABBV", "CVX", "CRM", "BAC", "NFLX", "PEP", "KO",
            "ADBE", "WMT", "TMO", "ACN", "MCD", "CSCO", "ABT", "DHR", "TXN",
            "AMGN", "NKE", "NEE", "PM", "ORCL", "WFC", "QCOM", "MS", "INTC",
            "UNP", "IBM", "GS", "RTX", "CAT",
        ]

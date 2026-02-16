# algo_trader

A modular, Python-based algorithmic trading framework for backtesting and paper trading. Built around pluggable trading strategies, multi-strategy signal aggregation, and risk-managed portfolio tracking — with execution via the Alpaca paper trading API.

---

## Table of Contents

- [Features](#features)
- [Architecture Overview](#architecture-overview)
- [Project Structure](#project-structure)
- [Installation](#installation)
- [Configuration](#configuration)
- [Quick Start](#quick-start)
- [Core Components](#core-components)
  - [BaseStrategy](#basestrategy)
  - [DataFeed](#datafeed)
  - [Portfolio](#portfolio)
  - [TradingEngine](#tradingengine)
- [Writing a Strategy](#writing-a-strategy)
- [Multi-Strategy Mode](#multi-strategy-mode)
- [Risk Management](#risk-management)
- [API Integrations](#api-integrations)
- [Dependencies](#dependencies)

---

## Features

- **Pluggable strategies** — inherit from `BaseStrategy` and drop in any trading logic
- **Hot-swappable strategies** — replace or add strategies at runtime without restarting
- **Multi-strategy signal aggregation** — majority vote with strength weighting across multiple active strategies
- **Portfolio tracking** — cash, positions, realized and unrealized P&L
- **Risk management** — configurable stop-loss and take-profit per position
- **Market data** — historical and real-time OHLCV data via yfinance with local CSV caching
- **Paper trading execution** — order routing via Alpaca's paper trading API
- **Sentiment analysis** — news data ingestion via NewsAPI + VADER sentiment scoring
- **Rich terminal UI** — monitoring and logging via the `rich` library
- **Pydantic-based configuration** — environment-variable-driven settings with validation

---

## Architecture Overview

```
Market Data (yfinance)
        │
        ▼
  DataFeed.get_bars()          ← OHLCV DataFrame
        │
        ▼
  TradingEngine.run_once()
        │
        ├─► Strategy 1 ─┐
        ├─► Strategy 2 ─┼─► Signal Aggregation ─► Signal (BUY/SELL/HOLD)
        └─► Strategy N ─┘                              │
                                                       ▼
                                              Portfolio.open_position()
                                              Portfolio.close_position()
                                                       │
                                                       ▼
                                              Alpaca API (execution)
```

**Key design patterns:**

- **Strategy Pattern** — abstract `BaseStrategy` enables fully interchangeable trading logic
- **Signal Aggregation** — multi-strategy majority vote with confidence-weighted tie-breaking
- **Callback Pattern** — engine notifies external systems (paper trader, backtester) on signal fire
- **Configuration Injection** — Pydantic Settings reads from `.env` with typed validation

---

## Project Structure

```
algo_trader/
├── config.py                  # Pydantic-based configuration (reads from .env)
├── requirements.txt           # Python dependencies
├── .env.example               # Environment variable template
│
├── core/                      # Core trading engine and data components
│   ├── __init__.py            # Public API exports
│   ├── base_strategy.py       # Abstract BaseStrategy, Signal, SignalType
│   ├── data_feed.py           # yfinance market data wrapper with caching
│   ├── engine.py              # TradingEngine — orchestrates strategy → signal → order
│   └── portfolio.py           # Portfolio, Position, Trade data models
│
├── strategies/                # Place custom strategy implementations here
├── modules/                   # Place custom modules (indicators, analyzers) here
├── utils/                     # Place utility functions here
│
├── data/
│   └── historical/            # CSV cache for downloaded market data
└── logs/                      # Log output directory
```

---

## Installation

**Requirements:** Python 3.10+

```bash
git clone <your-repo-url>
cd algo_trader
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

---

## Configuration

Copy the example environment file and fill in your credentials:

```bash
cp .env.example .env
```

Edit `.env`:

```env
# Alpaca paper trading credentials
ALPACA_API_KEY=your_paper_api_key_here
ALPACA_SECRET_KEY=your_paper_secret_key_here
ALPACA_PAPER=true

# NewsAPI key (free tier: 100 requests/day)
NEWS_API_KEY=your_newsapi_key_here

# Portfolio settings
INITIAL_CAPITAL=100000.0
MAX_POSITION_PCT=0.10       # Max 10% of portfolio per position

# Risk management
STOP_LOSS_PCT=0.05          # 5% stop loss
TAKE_PROFIT_PCT=0.15        # 15% take profit
```

**All configuration parameters and their defaults:**

| Parameter | Default | Description |
|---|---|---|
| `ALPACA_API_KEY` | — | Alpaca API key (required) |
| `ALPACA_SECRET_KEY` | — | Alpaca secret key (required) |
| `ALPACA_PAPER` | `true` | Use paper trading endpoint |
| `NEWS_API_KEY` | — | NewsAPI key for sentiment analysis |
| `INITIAL_CAPITAL` | `100000.0` | Starting portfolio value |
| `MAX_POSITION_PCT` | `0.10` | Max portfolio % per position |
| `STOP_LOSS_PCT` | `0.05` | Stop loss threshold |
| `TAKE_PROFIT_PCT` | `0.15` | Take profit threshold |
| `DATA_CACHE_DIR` | `data/historical` | Historical data CSV cache |
| `LOG_DIR` | `logs` | Log file directory |

---

## Quick Start

```python
from core import BaseStrategy, Signal, SignalType, DataFeed, Portfolio, TradingEngine
from config import settings

# 1. Define your strategy
class MyStrategy(BaseStrategy):
    def default_params(self):
        return {"sma_window": 20}

    def generate_signals(self, symbol, data):
        sma = data["close"].rolling(self.params["sma_window"]).mean()
        current = data["close"].iloc[-1]
        prev = data["close"].iloc[-2]

        if prev < sma.iloc[-2] and current > sma.iloc[-1]:
            return Signal(symbol, SignalType.BUY, strength=0.8,
                          price=current, reason="Price crossed above SMA")
        elif prev > sma.iloc[-2] and current < sma.iloc[-1]:
            return Signal(symbol, SignalType.SELL, strength=0.8,
                          price=current, reason="Price crossed below SMA")
        return Signal(symbol, SignalType.HOLD, strength=0.5,
                      price=current, reason="No crossover")

# 2. Initialize components
feed = DataFeed()
portfolio = Portfolio(initial_capital=settings.initial_capital)

universe = ["AAPL", "MSFT", "GOOGL"]
engine = TradingEngine(universe=universe, on_signal=lambda sig: print(sig))

# 3. Set strategy and run
engine.set_strategy(MyStrategy(name="sma_cross"))

signals = engine.run_once(period="6mo", interval="1d")
for signal in signals:
    print(f"{signal.symbol}: {signal.signal_type.value} @ {signal.price:.2f}")
```

---

## Core Components

### BaseStrategy

**File:** `core/base_strategy.py`

Abstract base class for all trading strategies. Inherit from this and implement `default_params()` and `generate_signals()`.

#### `Signal` dataclass

| Field | Type | Description |
|---|---|---|
| `symbol` | `str` | Ticker symbol |
| `signal_type` | `SignalType` | `BUY`, `SELL`, or `HOLD` |
| `strength` | `float` | Confidence score 0.0–1.0 |
| `price` | `float` | Reference price at signal time |
| `reason` | `str` | Human-readable explanation |
| `metadata` | `dict` | Optional extra data |

#### `BaseStrategy` interface

```python
class BaseStrategy(ABC):
    def default_params(self) -> dict:
        """Return default parameter dictionary."""
        ...

    def generate_signals(self, symbol: str, data: pd.DataFrame) -> Signal:
        """
        Core strategy logic. Receives OHLCV DataFrame and returns a Signal.
        DataFrame columns: open, high, low, close, volume
        Index: DatetimeIndex (UTC), oldest first
        """
        ...

    # Optional hooks
    def on_trade_executed(self, symbol, signal, filled_price): ...
    def on_bar(self, symbol, data): ...

    # Runtime parameter updates
    def update_params(self, **kwargs): ...
    def get_params(self) -> dict: ...
```

---

### DataFeed

**File:** `core/data_feed.py`

Wraps yfinance with optional local CSV caching.

#### Methods

**`get_bars(symbol, period, interval, use_cache=False) → pd.DataFrame`**

Fetch OHLCV bars for a symbol.

| Argument | Options |
|---|---|
| `period` | `1d`, `5d`, `1mo`, `3mo`, `6mo`, `1y`, `2y`, `5y`, `10y`, `ytd`, `max` |
| `interval` | `1m`, `5m`, `15m`, `30m`, `60m`, `90m`, `1h`, `1d`, `5d`, `1wk`, `1mo`, `3mo` |

Returns a DataFrame with lowercase columns: `open`, `high`, `low`, `close`, `volume`.

```python
feed = DataFeed()
data = feed.get_bars("AAPL", period="3mo", interval="1d")
```

**`get_latest_price(symbol) → float`**

Returns the most recent closing price.

**`get_earnings_calendar(days_ahead=7) → dict`**

Fetches upcoming earnings dates for the default watchlist (top 50 S&P 500 by market cap) within `days_ahead` days.

---

### Portfolio

**File:** `core/portfolio.py`

Tracks cash, positions, and trade history. Calculates P&L.

#### `Position` dataclass

| Field | Description |
|---|---|
| `symbol` | Ticker |
| `qty` | Number of shares |
| `avg_cost` | Average fill price |
| `opened_at` | Position open datetime |
| `stop_loss` | Stop loss price |
| `take_profit` | Take profit price |

**Methods:** `cost_basis()`, `unrealised_pnl(price)`, `unrealised_pct(price)`, `should_stop_loss(price)`, `should_take_profit(price)`

#### `Portfolio` methods

```python
portfolio = Portfolio(initial_capital=100_000)

# Open / close positions
portfolio.open_position(symbol, qty, price, timestamp)
portfolio.close_position(symbol, price, timestamp)

# Queries
portfolio.equity(prices)                       # dict of {symbol: price}
portfolio.position_value(symbol, price)
portfolio.max_buy_qty(symbol, price, equity)   # respects MAX_POSITION_PCT
portfolio.is_invested(symbol)
portfolio.summary(prices)                      # full portfolio summary dict
```

---

### TradingEngine

**File:** `core/engine.py`

Orchestrates the strategy → signal → callback pipeline. Supports single and multi-strategy modes with hot-swapping.

#### Setup

```python
engine = TradingEngine(
    universe=["AAPL", "MSFT", "TSLA"],
    on_signal=my_callback_fn      # called with each fired Signal
)
```

#### Strategy management

```python
engine.set_strategy(strategy)          # replace all strategies
engine.add_strategy(strategy)          # add to multi-strategy pool
engine.remove_strategy("name")         # remove by strategy name
engine.list_strategies()               # list active strategies
```

#### Running

```python
# Fetch data for all symbols, evaluate signals, fire callbacks
signals = engine.run_once(period="6mo", interval="1d")
```

#### Signal aggregation (multi-strategy)

When multiple strategies are active, `engine.evaluate(symbol, data)` aggregates signals using **majority vote with strength weighting**:

1. Each strategy produces a `Signal`
2. Signals are grouped by `SignalType`
3. The type with the most votes wins (ties favor `HOLD`)
4. The highest-strength signal of the winning type is returned

---

## Writing a Strategy

1. Create a file in `strategies/`, e.g. `strategies/rsi_strategy.py`
2. Inherit from `BaseStrategy`
3. Implement `default_params()` and `generate_signals()`

```python
import pandas_ta as ta
from core import BaseStrategy, Signal, SignalType

class RSIStrategy(BaseStrategy):
    def default_params(self):
        return {
            "rsi_period": 14,
            "oversold": 30,
            "overbought": 70,
        }

    def generate_signals(self, symbol, data):
        rsi = ta.rsi(data["close"], length=self.params["rsi_period"])
        current_rsi = rsi.iloc[-1]
        current_price = data["close"].iloc[-1]

        if current_rsi < self.params["oversold"]:
            return Signal(symbol, SignalType.BUY, strength=0.9,
                          price=current_price,
                          reason=f"RSI oversold: {current_rsi:.1f}")
        elif current_rsi > self.params["overbought"]:
            return Signal(symbol, SignalType.SELL, strength=0.9,
                          price=current_price,
                          reason=f"RSI overbought: {current_rsi:.1f}")
        return Signal(symbol, SignalType.HOLD, strength=0.5,
                      price=current_price,
                      reason=f"RSI neutral: {current_rsi:.1f}")
```

**Updating parameters at runtime:**

```python
strategy = RSIStrategy(name="rsi")
strategy.update_params(rsi_period=21, oversold=25)
```

---

## Multi-Strategy Mode

Run multiple strategies simultaneously and let the engine aggregate signals:

```python
engine = TradingEngine(universe=universe, on_signal=callback)

engine.add_strategy(RSIStrategy(name="rsi"))
engine.add_strategy(SMACrossStrategy(name="sma_cross"))
engine.add_strategy(MACDStrategy(name="macd"))

# Engine aggregates all three signals per symbol
signals = engine.run_once(period="6mo", interval="1d")
```

Hot-swap a strategy without stopping:

```python
engine.remove_strategy("sma_cross")
engine.add_strategy(BollingerBandStrategy(name="bbands"))
```

---

## Risk Management

Stop-loss and take-profit levels are set automatically when a position is opened, using the thresholds in your `.env` configuration.

```
stop_loss  = entry_price × (1 - STOP_LOSS_PCT)
take_profit = entry_price × (1 + TAKE_PROFIT_PCT)
```

Check trigger conditions on each bar:

```python
position = portfolio.positions["AAPL"]
if position.should_stop_loss(current_price):
    portfolio.close_position("AAPL", current_price, timestamp)
elif position.should_take_profit(current_price):
    portfolio.close_position("AAPL", current_price, timestamp)
```

Position sizing is enforced by `Portfolio.max_buy_qty()`, which caps any single position at `MAX_POSITION_PCT` of total portfolio equity.

---

## API Integrations

| Service | Library | Purpose | Key Config |
|---|---|---|---|
| [Alpaca Markets](https://alpaca.markets) | `alpaca-py` | Paper trading execution | `ALPACA_API_KEY`, `ALPACA_SECRET_KEY` |
| [yfinance](https://github.com/ranaroussi/yfinance) | `yfinance` | OHLCV market data | None (free) |
| [NewsAPI](https://newsapi.org) | `newsapi-python` | News headlines for sentiment | `NEWS_API_KEY` |
| [VADER](https://github.com/cjhutto/vaderSentiment) | `vaderSentiment` | Sentiment scoring | None (local) |

---

## Dependencies

```
pandas >= 2.2.0
numpy >= 1.26.0
pandas-ta >= 0.3.14b0
yfinance >= 0.2.38
alpaca-py >= 0.13.0
vaderSentiment >= 3.3.2
newsapi-python >= 0.2.7
pydantic >= 2.6.0
pydantic-settings >= 2.2.0
python-dotenv >= 1.0.1
requests >= 2.31.0
aiohttp >= 3.9.0
schedule >= 1.2.1
rich >= 13.7.0
pytz >= 2024.1
```

Install all dependencies:

```bash
pip install -r requirements.txt
```

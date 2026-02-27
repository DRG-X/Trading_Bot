# Binance Futures Trading Bot

A Python CLI application for placing MARKET and LIMIT orders on Binance USDT-M Futures Testnet. Built with a layered architecture, Pydantic validation, structured logging, and clean error handling throughout.

---

## Project Structure

```
trading_bot/
├── bot/
│   ├── __init__.py
│   ├── client.py          # Binance Futures Testnet client wrapper
│   ├── logging_config.py  # Rotating file handler setup
│   ├── orders.py          # Order placement and response parsing
│   └── validators.py      # Pydantic input validation
├── logs/
├── cli.py                 # CLI entry point (argparse + Rich)
├── .env.example
├── requirements.txt
└── README.md
```

---

## Architecture

The code is split into four layers with strict separation of concerns:

- **`cli.py`** — parses and validates raw user input, calls the orders layer, and renders output. No business logic.
- **`bot/validators.py`** — a Pydantic `OrderRequest` model that normalises input, enforces types, and applies cross-field rules (e.g. LIMIT requires a price).
- **`bot/orders.py`** — translates a validated request into API parameters, calls the client, and returns a typed `OrderResult`. MARKET orders perform a follow-up `futures_get_order` call after a short delay to confirm the final fill state, since Binance can return `status=NEW` in the initial response even when the order is already filled.
- **`bot/client.py`** — wraps `python-binance`, handles all API communication, logs every request and response, and converts Binance exceptions into a single `BinanceClientError` type.

---

## Setup

**Requirements:** Python 3.10+, a free [Binance Futures Testnet](https://testnet.binancefuture.com) account.

```bash
# Clone and enter the project
git clone https://github.com/your-username/trading-bot.git
cd trading_bot

# Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

**Credentials:**

```bash
cp .env.example .env
```

Edit `.env` with your testnet API key and secret:

```
BINANCE_API_KEY=your_key_here
BINANCE_API_SECRET=your_secret_here
```

The `.env` file is loaded automatically at startup. It is listed in `.gitignore` and should never be committed.

---

## Usage

```
python cli.py --symbol <SYMBOL> --side <BUY|SELL> --type <MARKET|LIMIT> --quantity <QTY> [--price <PRICE>]
```

| Option | Required | Description |
|---|---|---|
| `--symbol` | Yes | Trading pair, e.g. `BTCUSDT` |
| `--side` | Yes | `BUY` or `SELL` |
| `--type` | Yes | `MARKET` or `LIMIT` |
| `--quantity` | Yes | Contract quantity, must be > 0 |
| `--price` | LIMIT only | Limit price, must be > 0 |

Symbol, side, and type are case-insensitive — `btcusdt`, `buy`, `market` all work.

---

## Examples

**Market BUY:**
```bash
python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.001
```

```
╭─ Trading Bot — Binance Futures Testnet ─╮
│ Placing MARKET BUY order for 0.001 BTCUSDT │
╰─────────────────────────────────────────╯

╭─ Order Summary ────────────────────────╮
│ Field           │ Value                │
│ Order ID        │ 3427849201           │
│ Symbol          │ BTCUSDT              │
│ Side            │ BUY                  │
│ Type            │ MARKET               │
│ Status          │ FILLED               │
│ Orig Qty        │ 0.001                │
│ Executed Qty    │ 0.001                │
│ Avg Fill Price  │ 68432.10             │
╰─────────────────────────────────────────╯

╭─────────────────────────────────────────╮
│ ✔  Order FILLED successfully.           │
╰─────────────────────────────────────────╯
```

**Limit SELL:**
```bash
python cli.py --symbol ETHUSDT --side SELL --type LIMIT --quantity 0.05 --price 3800.00
```

```
╭─ Order Summary ────────────────────────╮
│ Field           │ Value                │
│ Order ID        │ 9918273645           │
│ Symbol          │ ETHUSDT              │
│ Side            │ SELL                 │
│ Type            │ LIMIT                │
│ Status          │ NEW                  │
│ Orig Qty        │ 0.05                 │
│ Executed Qty    │ 0                    │
│ Limit Price     │ 3800.00              │
│ Time In Force   │ GTC                  │
╰─────────────────────────────────────────╯

╭─────────────────────────────────────────╮
│ ⏳  Order is NEW (open).                │
╰─────────────────────────────────────────╯
```

---

## Logging

Logs are written to `logs/trading_bot.log` with a rotating file handler (5 MB max, 5 backups). The console only shows warnings and errors; the file captures everything.

**Format:**
```
2024-05-01T14:32:01 | INFO     | bot.client | API REQUEST  → futures_create_order | payload={...}
2024-05-01T14:32:02 | INFO     | bot.client | API RESPONSE ← status=FILLED | response={...}
2024-05-01T14:32:02 | INFO     | bot.orders | MARKET order confirmed | orderId=3427849201 status=FILLED executedQty=0.001
```

Every request payload and API response is logged. Errors include the Binance error code where available.

---

## Error Handling

The app never surfaces a raw traceback. All exceptions are caught at the appropriate layer and converted to user-facing messages:

| Scenario | Behaviour |
|---|---|
| Missing required flag | argparse prints usage and exits |
| Invalid side / type / quantity | Pydantic validation error, clean message |
| LIMIT order without `--price` | Caught at validation, clear message |
| Invalid or missing API keys | `BinanceClientError`, clean message |
| Binance API error (e.g. `-1121`) | Error code and message shown |
| Network failure | Caught and reported without traceback |

---

## Assumptions

- **Testnet only.** The client is initialised with `testnet=True`, which points all futures endpoints to `https://testnet.binancefuture.com`. No changes to any other file are needed to swap to production — only this flag and the credentials.
- **LIMIT orders use `GTC`.** `timeInForce` is hardcoded to Good-Till-Cancelled, which is Binance's required value for futures LIMIT orders.
- **Quantity precision is caller-controlled.** The bot sends whatever quantity you pass. Binance enforces `LOT_SIZE` server-side and returns a `-1111` error if the precision is invalid for the symbol.
- **`logs/` is auto-created** on first run if it doesn't exist.
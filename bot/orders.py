"""
orders.py
---------
Business logic layer responsible for translating validated ``OrderRequest``
objects into Binance API calls and returning clean, structured responses.

Rules:
* Contains no CLI logic and does not print anything.
* Catches ``BinanceClientError`` and re-raises as ``OrderError`` so callers
  deal with a single, well-defined exception type.
* Formats a human-readable ``OrderResult`` dataclass for the CLI to display.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Optional

from bot.client import BinanceFuturesClient, BinanceClientError
from bot.logging_config import get_logger
from bot.validators import OrderRequest, OrderType

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Public result / error types
# ---------------------------------------------------------------------------

@dataclass
class OrderResult:
    """
    Clean representation of a successful order response.

    All monetary values are kept as strings so they preserve the precision
    returned by the exchange.
    """

    order_id: int
    client_order_id: str
    symbol: str
    side: str
    order_type: str
    status: str
    orig_qty: str
    executed_qty: str
    avg_price: Optional[str]
    price: Optional[str]
    time_in_force: Optional[str]
    raw: dict = field(repr=False)

    # ------------------------------------------------------------------
    # Convenience
    # ------------------------------------------------------------------

    @property
    def is_filled(self) -> bool:
        return self.status == "FILLED"

    @property
    def is_open(self) -> bool:
        return self.status in {"NEW", "PARTIALLY_FILLED"}


class OrderError(Exception):
    """
    Raised by the orders layer when an order cannot be placed.

    Attributes:
        message:     Human-readable description.
        error_code:  Binance error code, if available.
        status_code: HTTP status code, if available.
    """

    def __init__(
        self,
        message: str,
        error_code: int | None = None,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.error_code = error_code
        self.status_code = status_code


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _parse_response(raw: dict) -> OrderResult:
    """Convert a raw Binance API dict into an ``OrderResult``."""
    avg_price_raw = raw.get("avgPrice")
    price_raw = raw.get("price")

    # Binance returns "0" or "0.00000" for market-order prices
    avg_price = avg_price_raw if avg_price_raw and avg_price_raw != "0" else None
    price = price_raw if price_raw and price_raw != "0" else None

    return OrderResult(
        order_id=int(raw["orderId"]),
        client_order_id=raw.get("clientOrderId", ""),
        symbol=raw["symbol"],
        side=raw["side"],
        order_type=raw["type"],
        status=raw["status"],
        orig_qty=raw.get("origQty", "0"),
        executed_qty=raw.get("executedQty", "0"),
        avg_price=avg_price,
        price=price,
        time_in_force=raw.get("timeInForce"),
        raw=raw,
    )


def _wrap_client_error(exc: BinanceClientError) -> OrderError:
    return OrderError(
        message=exc.message,
        error_code=exc.error_code,
        status_code=exc.status_code,
    )


# ---------------------------------------------------------------------------
# Public order functions
# ---------------------------------------------------------------------------

def place_market_order(
    request: OrderRequest,
    client: BinanceFuturesClient,
) -> OrderResult:
    """
    Place a MARKET order on Binance USDT-M Futures Testnet.

    Because Binance Futures can return ``status="NEW"`` and
    ``executedQty="0"`` in the immediate ``futures_create_order`` response
    (even when the fill happens within milliseconds), this function performs
    a follow-up ``futures_get_order`` call after a short delay to obtain the
    authoritative, confirmed execution state.

    Args:
        request: A validated :class:`~bot.validators.OrderRequest`.
        client:  An initialised :class:`~bot.client.BinanceFuturesClient`.

    Returns:
        An :class:`OrderResult` built from the *confirmed* order state,
        not the initial placement response.

    Raises:
        OrderError: If the placement or the confirmation call fails.
    """
    logger.info("Placing MARKET order | %s", request.as_log_dict())

    params = {
        "symbol": request.symbol,
        "side": request.side.value,
        "type": "MARKET",
        "quantity": str(request.quantity),
    }

    # -- Step 1: submit the order --------------------------------------------
    try:
        raw = client.create_order(**params)
    except BinanceClientError as exc:
        logger.error("MARKET order failed | %s", exc.message)
        raise _wrap_client_error(exc) from exc

    order_id = raw["orderId"]
    logger.info(
        "MARKET order accepted | orderId=%s status=%s — awaiting confirmation",
        order_id,
        raw.get("status"),
    )

    # -- Step 2: brief pause then fetch confirmed state ----------------------
    # Binance typically fills MARKET orders within milliseconds; 0.4 s is
    # enough headroom without making the CLI feel sluggish.
    time.sleep(0.4)

    try:
        confirmed_raw = client._client.futures_get_order(
            symbol=request.symbol,
            orderId=order_id,
        )
    except Exception as exc:
        # Confirmation fetch is best-effort: if it fails for any reason, log
        # the warning and fall back to the initial response rather than
        # raising — the order was already accepted by the exchange.
        logger.warning(
            "MARKET order confirmation fetch failed | orderId=%s error=%s "
            "— falling back to initial response",
            order_id,
            exc,
        )
        confirmed_raw = raw

    logger.info(
        "MARKET order confirmed | orderId=%s status=%s executedQty=%s",
        order_id,
        confirmed_raw.get("status"),
        confirmed_raw.get("executedQty"),
    )

    return _parse_response(confirmed_raw)


def place_limit_order(
    request: OrderRequest,
    client: BinanceFuturesClient,
) -> OrderResult:
    """
    Place a LIMIT order on Binance USDT-M Futures Testnet.

    ``timeInForce`` is hardcoded to ``GTC`` (Good-Till-Cancelled), which is
    the most common default and is required by the Binance API for LIMIT orders.

    Args:
        request: A validated :class:`~bot.validators.OrderRequest`.
                 ``request.price`` must not be ``None``.
        client:  An initialised :class:`~bot.client.BinanceFuturesClient`.

    Returns:
        A populated :class:`OrderResult`.

    Raises:
        OrderError: If the API call fails for any reason.
    """
    if request.price is None:
        raise OrderError("price is required for a LIMIT order")

    logger.info(
        "Placing LIMIT order | %s",
        request.as_log_dict(),
    )

    params = {
        "symbol": request.symbol,
        "side": request.side.value,
        "type": "LIMIT",
        "quantity": str(request.quantity),
        "price": str(request.price),
        "timeInForce": "GTC",
    }

    try:
        raw = client.create_order(**params)
    except BinanceClientError as exc:
        logger.error("LIMIT order failed | %s", exc.message)
        raise _wrap_client_error(exc) from exc

    result = _parse_response(raw)
    logger.info(
        "LIMIT order accepted | orderId=%s status=%s price=%s",
        result.order_id,
        result.status,
        result.price,
    )
    return result


# ---------------------------------------------------------------------------
# Dispatcher — used by cli.py
# ---------------------------------------------------------------------------

def place_order(
    request: OrderRequest,
    client: BinanceFuturesClient,
) -> OrderResult:
    """
    Route the request to the correct order function based on ``request.type``.

    Args:
        request: Validated order request.
        client:  Authenticated Binance client.

    Returns:
        ``OrderResult`` on success.

    Raises:
        OrderError: On any failure.
    """
    if request.type == OrderType.MARKET:
        return place_market_order(request, client)
    return place_limit_order(request, client)
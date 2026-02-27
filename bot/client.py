"""
client.py
---------
Thin wrapper around the ``python-binance`` client, scoped exclusively to
Binance USDT-M Futures Testnet.

Responsibilities:
* Read API credentials from environment variables.
* Expose ``futures_create_order`` as the single communication method.
* Log every outgoing request payload and every raw API response.
* Re-raise connectivity / authentication errors with a structured message.

No business logic, no CLI logic, no printing.
"""

from __future__ import annotations

import os
from typing import Any

from binance.client import Client
from binance.exceptions import BinanceAPIException, BinanceRequestException

from bot.logging_config import get_logger

logger = get_logger(__name__)

# Binance Futures Testnet base URLs
_FUTURES_TESTNET_URL = "https://testnet.binancefuture.com"


class BinanceClientError(Exception):
    """
    Raised when the Binance client encounters an unrecoverable error.

    Attributes:
        message:    Human-readable description.
        status_code: HTTP status code (if available).
        error_code:  Binance error code (if available).
    """

    def __init__(
        self,
        message: str,
        status_code: int | None = None,
        error_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.error_code = error_code


class BinanceFuturesClient:
    """
    Authenticated client for Binance USDT-M Futures Testnet.

    Credentials are loaded from the environment:
    * ``BINANCE_API_KEY``
    * ``BINANCE_API_SECRET``

    Example::

        client = BinanceFuturesClient()
        response = client.create_order(symbol="BTCUSDT", side="BUY",
                                       order_type="MARKET", quantity="0.001")
    """

    def __init__(self) -> None:
        api_key = os.environ.get("BINANCE_API_KEY", "").strip()
        api_secret = os.environ.get("BINANCE_API_SECRET", "").strip()

        if not api_key or not api_secret:
            raise BinanceClientError(
                "BINANCE_API_KEY and BINANCE_API_SECRET must be set in the "
                "environment (or in a .env file loaded before startup)."
            )

        logger.debug("Initialising Binance Futures Testnet client.")

        # python-binance lets us override the base URL through the
        # ``futures_*`` testnet flag added in recent versions.
        self._client = Client(
            api_key=api_key,
            api_secret=api_secret,
            testnet=True,         # redirects futures endpoints to testnet
        )

        # Explicitly override the futures base URL for safety
        self._client.FUTURES_URL = _FUTURES_TESTNET_URL + "/fapi"

        logger.info("Binance Futures Testnet client initialised successfully.")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def create_order(self, **params: Any) -> dict:
        """
        Place a single futures order and return the raw response dict.

        All keyword arguments are forwarded verbatim to the Binance
        ``futures_create_order`` endpoint.

        Args:
            **params: Any parameters accepted by the Binance API
                      (``symbol``, ``side``, ``type``, ``quantity``,
                      ``price``, ``timeInForce``, …).

        Returns:
            The parsed JSON response from the Binance API.

        Raises:
            BinanceClientError: For API errors, auth failures, or
                                 network problems.
        """
        logger.info("API REQUEST  → futures_create_order | payload=%s", params)

        try:
            response: dict = self._client.futures_create_order(**params)
        except BinanceAPIException as exc:
            logger.error(
                "API RESPONSE ← BinanceAPIException | status=%s code=%s msg=%s",
                exc.status_code,
                exc.code,
                exc.message,
            )
            raise BinanceClientError(
                message=f"Binance API error {exc.code}: {exc.message}",
                status_code=exc.status_code,
                error_code=exc.code,
            ) from exc

        except BinanceRequestException as exc:
            logger.error(
                "NETWORK ERROR ← BinanceRequestException | msg=%s", exc.message
            )
            raise BinanceClientError(
                message=f"Network error communicating with Binance: {exc.message}"
            ) from exc

        except Exception as exc:  # pragma: no cover – safety net
            logger.exception("UNEXPECTED ERROR during futures_create_order")
            raise BinanceClientError(
                message=f"Unexpected error: {exc}"
            ) from exc

        logger.info("API RESPONSE ← status=%s | response=%s", response.get("status"), response)
        return response

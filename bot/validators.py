"""
validators.py
-------------
Pydantic v2 data model for validating all incoming order parameters before
they reach the API layer.  Keeps business-rule enforcement in one place so
that every entry-point (CLI, tests, future REST gateway) benefits from the
same guarantees.
"""

from __future__ import annotations

from decimal import Decimal
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, model_validator, field_validator

from bot.logging_config import get_logger

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class OrderSide(str, Enum):
    """Valid order sides."""
    BUY = "BUY"
    SELL = "SELL"


class OrderType(str, Enum):
    """Supported order types."""
    MARKET = "MARKET"
    LIMIT = "LIMIT"


# ---------------------------------------------------------------------------
# Request model
# ---------------------------------------------------------------------------

class OrderRequest(BaseModel):
    """
    Validated representation of a single order request.

    Attributes:
        symbol:   Trading pair in uppercase (e.g. ``BTCUSDT``).
        side:     ``BUY`` or ``SELL``.
        type:     ``MARKET`` or ``LIMIT``.
        quantity: Positive contract quantity.
        price:    Required when *type* is ``LIMIT``; ignored for ``MARKET``.
    """

    symbol: str = Field(..., min_length=1, description="e.g. BTCUSDT")
    side: OrderSide
    type: OrderType
    quantity: Decimal = Field(..., gt=0, description="Must be > 0")
    price: Optional[Decimal] = Field(
        default=None,
        gt=0,
        description="Required for LIMIT orders",
    )

    # ------------------------------------------------------------------
    # Field validators
    # ------------------------------------------------------------------

    @field_validator("symbol", mode="before")
    @classmethod
    def normalise_symbol(cls, value: str) -> str:
        """Strip whitespace and force uppercase."""
        normalised = str(value).strip().upper()
        if not normalised:
            raise ValueError("symbol must not be empty")
        return normalised

    # ------------------------------------------------------------------
    # Model-level (cross-field) validators
    # ------------------------------------------------------------------

    @model_validator(mode="after")
    def price_required_for_limit(self) -> "OrderRequest":
        """Reject LIMIT orders that have no price."""
        if self.type == OrderType.LIMIT and self.price is None:
            raise ValueError(
                "price is required for LIMIT orders — pass --price <value>"
            )
        return self

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def as_log_dict(self) -> dict:
        """Return a loggable dictionary (price omitted when None)."""
        data: dict = {
            "symbol": self.symbol,
            "side": self.side.value,
            "type": self.type.value,
            "quantity": str(self.quantity),
        }
        if self.price is not None:
            data["price"] = str(self.price)
        return data

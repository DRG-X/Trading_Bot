"""
cli.py
------
Command-line interface for the Binance Futures Testnet trading bot.
Uses stdlib argparse — zero external version-conflict risk.

Usage examples
--------------
Market BUY:
    python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.001

Limit SELL:
    python cli.py --symbol ETHUSDT --side SELL --type LIMIT --quantity 0.01 --price 3200.00

Notes
-----
* Loads .env from the project root automatically.
* Never prints raw JSON — only a clean Rich table summary.
* Never lets an unhandled exception propagate to the terminal.
"""

import argparse
import sys
from decimal import Decimal, InvalidOperation
from typing import Optional

from dotenv import load_dotenv
from pydantic import ValidationError
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich import box

from bot.client import BinanceFuturesClient, BinanceClientError
from bot.logging_config import setup_logging, get_logger
from bot.orders import OrderResult, OrderError, place_order
from bot.validators import OrderRequest

# ---------------------------------------------------------------------------
# Bootstrap — must happen before any bot imports that trigger logging
# ---------------------------------------------------------------------------
load_dotenv()
setup_logging()

logger = get_logger(__name__)
console = Console()
error_console = Console(stderr=True)


# ---------------------------------------------------------------------------
# Argument parser
# ---------------------------------------------------------------------------

def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cli.py",
        description="Place MARKET and LIMIT orders on Binance Futures Testnet (USDT-M).",
        formatter_class=argparse.RawTextHelpFormatter,
        epilog=(
            "Examples:\n"
            "  python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.001\n"
            "  python cli.py --symbol ETHUSDT --side SELL --type LIMIT --quantity 0.05 --price 3800.00"
        ),
    )
    parser.add_argument(
        "--symbol",
        required=True,
        metavar="SYMBOL",
        help="Trading pair, e.g. BTCUSDT",
    )
    parser.add_argument(
        "--side",
        required=True,
        metavar="SIDE",
        help="Order direction: BUY or SELL",
    )
    parser.add_argument(
        "--type",
        dest="order_type",
        required=True,
        metavar="TYPE",
        help="Order type: MARKET or LIMIT",
    )
    parser.add_argument(
        "--quantity",
        required=True,
        metavar="QTY",
        help="Positive contract quantity, e.g. 0.001",
    )
    parser.add_argument(
        "--price",
        required=False,
        default=None,
        metavar="PRICE",
        help="Limit price — required for LIMIT orders",
    )
    return parser


# ---------------------------------------------------------------------------
# Display helpers
# ---------------------------------------------------------------------------

def _render_result(result: OrderResult) -> None:
    """Print a clean, human-readable order summary."""
    table = Table(
        title="Order Summary",
        box=box.ROUNDED,
        show_header=True,
        header_style="bold cyan",
        min_width=52,
    )
    table.add_column("Field", style="dim", width=20)
    table.add_column("Value", style="bold white")

    rows = [
        ("Order ID",        str(result.order_id)),
        ("Client Order ID", result.client_order_id),
        ("Symbol",          result.symbol),
        ("Side",            result.side),
        ("Type",            result.order_type),
        ("Status",          result.status),
        ("Orig Qty",        result.orig_qty),
        ("Executed Qty",    result.executed_qty),
    ]

    if result.price:
        rows.append(("Limit Price",    result.price))
    if result.avg_price:
        rows.append(("Avg Fill Price", result.avg_price))
    if result.time_in_force:
        rows.append(("Time In Force",  result.time_in_force))

    for label, value in rows:
        table.add_row(label, value)

    console.print(table)

    if result.is_filled:
        console.print(
            Panel("[bold green]✔  Order FILLED successfully.[/bold green]", expand=False)
        )
    elif result.is_open:
        console.print(
            Panel(
                f"[bold yellow]⏳  Order is {result.status} (open).[/bold yellow]",
                expand=False,
            )
        )
    else:
        console.print(
            Panel(f"[bold cyan]ℹ  Order status: {result.status}[/bold cyan]", expand=False)
        )


def _abort(message: str, exit_code: int = 1) -> None:
    """Log, print a styled error panel to stderr, and exit."""
    logger.error("CLI abort | %s", message)
    error_console.print(
        Panel(f"[bold red]✖  {message}[/bold red]", title="Error", expand=False)
    )
    sys.exit(exit_code)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = _build_parser()
    args = parser.parse_args()

    logger.info(
        "CLI invoked | symbol=%s side=%s type=%s quantity=%s price=%s",
        args.symbol, args.side, args.order_type, args.quantity, args.price,
    )

    # -- Coerce quantity -----------------------------------------------------
    try:
        qty_decimal = Decimal(args.quantity)
    except InvalidOperation:
        _abort(f"Invalid quantity '{args.quantity}' — must be a positive number.")

    # -- Coerce price (optional) ---------------------------------------------
    price_decimal: Optional[Decimal] = None
    if args.price is not None:
        try:
            price_decimal = Decimal(args.price)
        except InvalidOperation:
            _abort(f"Invalid price '{args.price}' — must be a positive number.")

    # -- Pydantic validation -------------------------------------------------
    try:
        request = OrderRequest(
            symbol=args.symbol,
            side=args.side.upper(),
            type=args.order_type.upper(),
            quantity=qty_decimal,
            price=price_decimal,
        )
    except ValidationError as exc:
        messages = "; ".join(
            err["msg"].replace("Value error, ", "") for err in exc.errors()
        )
        logger.warning("Validation error | %s", messages)
        _abort(f"Input validation failed — {messages}")

    # -- Pre-flight summary --------------------------------------------------
    price_display = f" @ [magenta]{request.price}[/magenta]" if request.price else ""
    console.print(
        Panel(
            f"[bold]Placing [cyan]{request.type.value}[/cyan] "
            f"[green]{request.side.value}[/green] order "
            f"for [yellow]{request.quantity}[/yellow] {request.symbol}"
            f"{price_display}[/bold]",
            title="Trading Bot — Binance Futures Testnet",
            expand=False,
        )
    )

    # -- Initialise client ---------------------------------------------------
    try:
        client = BinanceFuturesClient()
    except BinanceClientError as exc:
        _abort(exc.message)

    # -- Place order ---------------------------------------------------------
    try:
        result = place_order(request, client)
    except OrderError as exc:
        code_suffix = f" (code: {exc.error_code})" if exc.error_code else ""
        _abort(f"{exc.message}{code_suffix}")
    except Exception as exc:
        logger.exception("Unexpected error in CLI main()")
        _abort(f"Unexpected error: {exc}")

    # -- Display result ------------------------------------------------------
    _render_result(result)


if __name__ == "__main__":
    main()
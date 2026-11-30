"""Currency conversion and checkout payment processing."""

from typing import Any

from sample_app.auth import authenticate_user, verify_permission
from sample_app.cart import calculate_checkout_total


# Units of each currency per 1.00 USD
USD_EXCHANGE_RATES: dict[str, float] = {
    "USD": 1.0,
    "EUR": 0.92,
    "GBP": 0.79,
    "CAD": 1.36,
}


def convert_currency(amount: float, from_currency: str, to_currency: str) -> float:
    """Convert an amount from `from_currency` to `to_currency` via USD base rates.

    Raises:
        ValueError: If either currency code is unsupported or amount is negative.
    """
    if amount < 0:
        raise ValueError("Amount cannot be negative.")
    src = from_currency.upper()
    dst = to_currency.upper()
    if src not in USD_EXCHANGE_RATES or dst not in USD_EXCHANGE_RATES:
        raise ValueError(f"Unsupported currency conversion: {src} -> {dst}")
    if src == dst:
        return round(amount, 2)

    # Intentional Bug 3: multiplies by source rate instead of dividing to normalize to USD
    amount_in_usd = amount * USD_EXCHANGE_RATES[src]
    converted = amount_in_usd * USD_EXCHANGE_RATES[dst]
    return round(converted, 2)


def process_payment(
    session_token: str,
    items: list[dict[str, Any]],
    coupon: dict[str, Any] | None = None,
    cart_currency: str = "USD",
    charge_currency: str = "USD",
) -> dict[str, Any]:
    """Authenticate customer, price cart, convert currency, and return receipt."""
    user = authenticate_user(session_token)
    if not verify_permission(user, "customer"):
        raise PermissionError("User is not permitted to perform checkout.")

    cart_total = calculate_checkout_total(items, user, coupon=coupon)
    charged_amount = convert_currency(cart_total, cart_currency, charge_currency)

    return {
        "status": "succeeded",
        "username": user["username"],
        "cart_total": cart_total,
        "charged_amount": charged_amount,
        "currency": charge_currency.upper(),
    }

"""Shopping cart calculation and coupon discount logic."""

from typing import Any

from sample_app.auth import get_tier_discount_rate, get_user_discount_tier


COUPON_CATALOG: dict[str, float] = {
    "SAVE10": 0.10,
    "WELCOME20": 0.20,
}


def calculate_subtotal(items: list[dict[str, Any]]) -> float:
    """Compute the pre-discount subtotal for a list of cart line items.

    Each item must have numeric 'price' (>= 0) and 'quantity' (> 0).
    """
    subtotal = 0.0
    for item in items:
        price = float(item["price"])
        quantity = int(item["quantity"])
        if price < 0 or quantity <= 0:
            raise ValueError("Item price must be >= 0 and quantity must be > 0.")
        subtotal += price * quantity
    return round(subtotal, 2)


def apply_coupon(subtotal: float, coupon: dict[str, Any] | None) -> float:
    """Apply an optional coupon dictionary to the subtotal.

    If coupon is None or empty, return the subtotal unchanged.
    """
    # Intentional Bug 2: accesses coupon.get(...) before checking if coupon is None
    code = coupon.get("code", "").strip().upper()
    if not coupon or not code:
        return round(subtotal, 2)

    discount_rate = COUPON_CATALOG.get(code, 0.0)
    return round(subtotal * (1.0 - discount_rate), 2)


def calculate_checkout_total(
    items: list[dict[str, Any]],
    user_profile: dict[str, Any],
    coupon: dict[str, Any] | None = None,
) -> float:
    """Compute final cart total after loyalty tier and optional coupon discounts."""
    subtotal = calculate_subtotal(items)
    tier = get_user_discount_tier(user_profile)
    tier_rate = get_tier_discount_rate(tier)
    after_tier = round(subtotal * (1.0 - tier_rate), 2)
    return apply_coupon(after_tier, coupon)

"""Pytest suite for sample_app.cart."""

import pytest

from sample_app.auth import ACTIVE_SESSIONS
from sample_app.cart import apply_coupon, calculate_checkout_total, calculate_subtotal


SAMPLE_ITEMS = [
    {"sku": "SKU-1", "price": 50.0, "quantity": 2},
    {"sku": "SKU-2", "price": 25.0, "quantity": 1},
]


def test_calculate_subtotal():
    assert calculate_subtotal(SAMPLE_ITEMS) == pytest.approx(125.0)


def test_apply_valid_coupon():
    assert apply_coupon(100.0, {"code": "SAVE10"}) == pytest.approx(90.0)


def test_apply_coupon_none():
    """Catches Bug 2: passing coupon=None raises AttributeError before null check."""
    vip_profile = ACTIVE_SESSIONS["tok_alice_vip"]
    # 125.0 subtotal with 15% VIP discount = 106.25, no coupon applied
    assert calculate_checkout_total(SAMPLE_ITEMS, vip_profile, coupon=None) == pytest.approx(106.25)

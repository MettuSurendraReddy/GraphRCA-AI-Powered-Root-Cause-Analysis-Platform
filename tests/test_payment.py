"""Pytest suite for sample_app.payment."""

import pytest

from sample_app.payment import convert_currency, process_payment


def test_convert_same_currency():
    assert convert_currency(75.5, "USD", "USD") == pytest.approx(75.5)


def test_convert_usd_to_eur():
    assert convert_currency(100.0, "USD", "EUR") == pytest.approx(92.0)


def test_convert_eur_to_usd():
    """Catches Bug 3: EUR -> USD multiplies by 0.92 instead of dividing by 0.92."""
    assert convert_currency(92.0, "EUR", "USD") == pytest.approx(100.0)


def test_process_payment_success():
    items = [{"sku": "SKU-9", "price": 100.0, "quantity": 1}]
    receipt = process_payment(
        session_token="tok_alice_vip",
        items=items,
        coupon={"code": "SAVE10"},
        cart_currency="USD",
        charge_currency="USD",
    )
    # 100.0 -> 15% VIP discount (85.0) -> 10% coupon (76.50)
    assert receipt["status"] == "succeeded"
    assert receipt["charged_amount"] == pytest.approx(76.50)

"""Pytest suite for sample_app.auth."""

import pytest

from sample_app.auth import (
    ACTIVE_SESSIONS,
    authenticate_user,
    get_user_discount_tier,
    verify_permission,
)


def test_authenticate_valid_user():
    profile = authenticate_user("tok_alice_vip")
    assert profile["username"] == "alice"
    assert verify_permission(profile, "customer") is True


def test_authenticate_invalid_token():
    with pytest.raises(PermissionError, match="Invalid or expired session token"):
        authenticate_user("tok_unknown")


def test_get_user_discount_tier_vip():
    profile = ACTIVE_SESSIONS["tok_alice_vip"]
    assert get_user_discount_tier(profile) == "vip"


def test_get_user_discount_tier_missing_preferences():
    """Catches Bug 1: legacy/guest profile without 'preferences' raises KeyError."""
    legacy_profile = ACTIVE_SESSIONS["tok_bob_legacy"]
    assert get_user_discount_tier(legacy_profile) == "standard"

"""Authentication and user profile tier helpers for the sample e-commerce app."""

from typing import Any


ACTIVE_SESSIONS: dict[str, dict[str, Any]] = {
    "tok_alice_vip": {
        "user_id": "u_101",
        "username": "alice",
        "role": "customer",
        "preferences": {"loyalty_tier": "vip", "currency": "USD"},
    },
    "tok_bob_legacy": {
        "user_id": "u_102",
        "username": "bob_legacy",
        "role": "customer",
        # Legacy account missing the optional 'preferences' dictionary
    },
    "tok_admin_01": {
        "user_id": "u_001",
        "username": "admin",
        "role": "admin",
        "preferences": {"loyalty_tier": "standard", "currency": "USD"},
    },
}

TIER_DISCOUNT_RATES: dict[str, float] = {
    "standard": 0.0,
    "silver": 0.05,
    "vip": 0.15,
}


def authenticate_user(session_token: str) -> dict[str, Any]:
    """Return the user profile for a valid session token.

    Raises:
        PermissionError: If the session token is missing or invalid.
    """
    if not session_token or session_token not in ACTIVE_SESSIONS:
        raise PermissionError("Invalid or expired session token.")
    return ACTIVE_SESSIONS[session_token]


def verify_permission(user_profile: dict[str, Any], required_role: str) -> bool:
    """Return True if the user holds the required role (admins bypass check)."""
    role = user_profile.get("role", "guest")
    return role == "admin" or role == required_role


def get_user_discount_tier(user_profile: dict[str, Any]) -> str:
    """Return the user's loyalty tier, defaulting to 'standard' if omitted."""
    # Intentional Bug 1: direct nested dict indexing raises KeyError for legacy/guest profiles
    return user_profile["preferences"]["loyalty_tier"]


def get_tier_discount_rate(tier: str) -> float:
    """Map a loyalty tier name to its decimal discount rate."""
    return TIER_DISCOUNT_RATES.get(tier, 0.0)

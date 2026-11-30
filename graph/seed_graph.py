"""Seed Neo4j AuraDB with the GraphRCA software knowledge graph."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from neo4j import Driver, GraphDatabase

try:
    import certifi

    os.environ.setdefault("SSL_CERT_FILE", certifi.where())
except ImportError:
    pass


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


COMPONENTS: list[dict[str, str]] = [
    {
        "name": "sample_app/auth.py",
        "file_path": "sample_app/auth.py",
        "description": "Handles session authentication, role permission checks, and user loyalty tier resolution.",
        "owner": "identity-team",
    },
    {
        "name": "sample_app/cart.py",
        "file_path": "sample_app/cart.py",
        "description": "Calculates line-item subtotals, loyalty tier discounts, and optional coupon promotions.",
        "owner": "checkout-team",
    },
    {
        "name": "sample_app/payment.py",
        "file_path": "sample_app/payment.py",
        "description": "Performs multi-currency conversion via USD base rates and executes checkout payment receipts.",
        "owner": "payments-team",
    },
]

DEPENDENCIES: list[tuple[str, str]] = [
    ("sample_app/cart.py", "sample_app/auth.py"),
    ("sample_app/payment.py", "sample_app/cart.py"),
    ("sample_app/payment.py", "sample_app/auth.py"),
]

REQUIREMENTS: list[dict[str, str]] = [
    {
        "req_id": "REQ-AUTH-01",
        "title": "Session Token & Role Verification",
        "description": "Valid session tokens resolve user profiles and enforce customer/admin permissions.",
        "priority": "HIGH",
        "component": "sample_app/auth.py",
    },
    {
        "req_id": "REQ-AUTH-02",
        "title": "Legacy & Guest Profile Tier Fallback",
        "description": "Users missing optional 'preferences' or 'loyalty_tier' keys must safely default to 'standard'.",
        "priority": "HIGH",
        "component": "sample_app/auth.py",
    },
    {
        "req_id": "REQ-CART-01",
        "title": "Cart Subtotal & Promo Calculations",
        "description": "Compute accurate line-item totals and stack loyalty tier + valid promo discounts.",
        "priority": "HIGH",
        "component": "sample_app/cart.py",
    },
    {
        "req_id": "REQ-CART-02",
        "title": "Null-Safe Optional Coupon Handling",
        "description": "Passing coupon=None or an empty coupon payload must return the subtotal unchanged without raising.",
        "priority": "MEDIUM",
        "component": "sample_app/cart.py",
    },
    {
        "req_id": "REQ-PAY-01",
        "title": "Bidirectional Multi-Currency Conversion",
        "description": "Convert amounts between any supported currency and USD accurately in both directions.",
        "priority": "CRITICAL",
        "component": "sample_app/payment.py",
    },
    {
        "req_id": "REQ-PAY-02",
        "title": "End-to-End Checkout Receipt Generation",
        "description": "Authenticate user, price cart, convert currency, and return a payment receipt dictionary.",
        "priority": "CRITICAL",
        "component": "sample_app/payment.py",
    },
]

TEST_CASES: list[dict[str, str]] = [
    {
        "node_id": "tests/test_auth.py::test_authenticate_valid_user",
        "name": "test_authenticate_valid_user",
        "file_path": "tests/test_auth.py",
        "component": "sample_app/auth.py",
    },
    {
        "node_id": "tests/test_auth.py::test_authenticate_invalid_token",
        "name": "test_authenticate_invalid_token",
        "file_path": "tests/test_auth.py",
        "component": "sample_app/auth.py",
    },
    {
        "node_id": "tests/test_auth.py::test_get_user_discount_tier_vip",
        "name": "test_get_user_discount_tier_vip",
        "file_path": "tests/test_auth.py",
        "component": "sample_app/auth.py",
    },
    {
        "node_id": "tests/test_auth.py::test_get_user_discount_tier_missing_preferences",
        "name": "test_get_user_discount_tier_missing_preferences",
        "file_path": "tests/test_auth.py",
        "component": "sample_app/auth.py",
    },
    {
        "node_id": "tests/test_cart.py::test_calculate_subtotal",
        "name": "test_calculate_subtotal",
        "file_path": "tests/test_cart.py",
        "component": "sample_app/cart.py",
    },
    {
        "node_id": "tests/test_cart.py::test_apply_valid_coupon",
        "name": "test_apply_valid_coupon",
        "file_path": "tests/test_cart.py",
        "component": "sample_app/cart.py",
    },
    {
        "node_id": "tests/test_cart.py::test_apply_coupon_none",
        "name": "test_apply_coupon_none",
        "file_path": "tests/test_cart.py",
        "component": "sample_app/cart.py",
    },
    {
        "node_id": "tests/test_payment.py::test_convert_same_currency",
        "name": "test_convert_same_currency",
        "file_path": "tests/test_payment.py",
        "component": "sample_app/payment.py",
    },
    {
        "node_id": "tests/test_payment.py::test_convert_usd_to_eur",
        "name": "test_convert_usd_to_eur",
        "file_path": "tests/test_payment.py",
        "component": "sample_app/payment.py",
    },
    {
        "node_id": "tests/test_payment.py::test_convert_eur_to_usd",
        "name": "test_convert_eur_to_usd",
        "file_path": "tests/test_payment.py",
        "component": "sample_app/payment.py",
    },
    {
        "node_id": "tests/test_payment.py::test_process_payment_success",
        "name": "test_process_payment_success",
        "file_path": "tests/test_payment.py",
        "component": "sample_app/payment.py",
    },
]

BUG_REPORTS: list[dict[str, str]] = [
    {
        "bug_id": "BUG-101",
        "title": "KeyError on migrated user accounts without preferences object",
        "description": "Legacy accounts created before v2 lacked the nested 'preferences' key, causing KeyError in profile readers.",
        "resolution": "Replaced direct indexing with chained .get('preferences', {}).get('loyalty_tier', 'standard').",
        "severity": "HIGH",
        "component": "sample_app/auth.py",
    },
    {
        "bug_id": "BUG-104",
        "title": "AttributeError when promo payload is None during express checkout",
        "description": "Calling .get() on an optional coupon argument before guarding against None crashed express checkouts.",
        "resolution": "Added an early `if not coupon:` guard before accessing coupon dictionary keys.",
        "severity": "MEDIUM",
        "component": "sample_app/cart.py",
    },
    {
        "bug_id": "BUG-109",
        "title": "Inverted FX conversion when charging non-USD carts",
        "description": "EUR and GBP amounts were multiplied by USD-per-unit quotes instead of divided when converting back to USD.",
        "resolution": "Normalized source currency via `amount / USD_EXCHANGE_RATES[src]` prior to multiplying by target rate.",
        "severity": "CRITICAL",
        "component": "sample_app/payment.py",
    },
]


def create_neo4j_driver() -> Driver:
    """Create and verify a Neo4j driver from environment variables."""
    load_dotenv(PROJECT_ROOT / ".env")
    uri = os.getenv("NEO4J_URI", "").strip()
    username = os.getenv("NEO4J_USERNAME", "").strip()
    password = os.getenv("NEO4J_PASSWORD", "").strip()

    if not uri or not username or not password:
        raise ValueError(
            "NEO4J_URI, NEO4J_USERNAME, and NEO4J_PASSWORD must be set in .env."
        )
    if "your-instance-id" in uri or "your_neo4j_password_here" in password:
        raise ValueError("Please replace placeholder Neo4j values in .env with real credentials.")

    driver = GraphDatabase.driver(uri, auth=(username, password))
    driver.verify_connectivity()
    return driver


def seed_knowledge_graph(driver: Driver | None = None) -> dict[str, Any]:
    """Replace this project's graph records and seed components, tests, and historical bugs."""
    owns_driver = driver is None
    active_driver = driver or create_neo4j_driver()

    try:
        with active_driver.session() as session:
            test_node_ids = [tc["node_id"] for tc in TEST_CASES]
            session.run(
                """
                MATCH (t:TestCase)-[:HAS_ANALYSIS]->(fa:FailureAnalysis)
                WHERE t.node_id IN $test_node_ids
                DETACH DELETE fa
                """,
                test_node_ids=test_node_ids,
            )
            session.run(
                """
                MATCH (n)
                WHERE (n:Component AND n.name IN $component_names)
                   OR (n:Requirement AND n.req_id IN $requirement_ids)
                   OR (n:TestCase AND n.node_id IN $test_node_ids)
                   OR (n:BugReport AND n.bug_id IN $bug_ids)
                DETACH DELETE n
                """,
                component_names=[item["name"] for item in COMPONENTS],
                requirement_ids=[item["req_id"] for item in REQUIREMENTS],
                test_node_ids=test_node_ids,
                bug_ids=[item["bug_id"] for item in BUG_REPORTS],
            )

            constraints = [
                "CREATE CONSTRAINT component_name IF NOT EXISTS FOR (c:Component) REQUIRE c.name IS UNIQUE",
                "CREATE CONSTRAINT requirement_id IF NOT EXISTS FOR (r:Requirement) REQUIRE r.req_id IS UNIQUE",
                "CREATE CONSTRAINT testcase_node_id IF NOT EXISTS FOR (t:TestCase) REQUIRE t.node_id IS UNIQUE",
                "CREATE CONSTRAINT bugreport_id IF NOT EXISTS FOR (b:BugReport) REQUIRE b.bug_id IS UNIQUE",
            ]
            for stmt in constraints:
                session.run(stmt)

            for comp in COMPONENTS:
                session.run(
                    """
                    CREATE (c:Component {
                        name: $name,
                        file_path: $file_path,
                        description: $description,
                        owner: $owner
                    })
                    """,
                    **comp,
                )

            for src, dst in DEPENDENCIES:
                session.run(
                    """
                    MATCH (s:Component {name: $src}), (d:Component {name: $dst})
                    CREATE (s)-[:DEPENDS_ON]->(d)
                    """,
                    src=src,
                    dst=dst,
                )

            for req in REQUIREMENTS:
                session.run(
                    """
                    MATCH (c:Component {name: $component})
                    CREATE (r:Requirement {
                        req_id: $req_id,
                        title: $title,
                        description: $description,
                        priority: $priority
                    })
                    CREATE (c)-[:IMPLEMENTS]->(r)
                    """,
                    **req,
                )

            for tc in TEST_CASES:
                session.run(
                    """
                    MATCH (c:Component {name: $component})
                    CREATE (t:TestCase {
                        node_id: $node_id,
                        name: $name,
                        file_path: $file_path,
                        last_status: "PENDING",
                        last_run_at: null
                    })
                    CREATE (t)-[:TESTS]->(c)
                    """,
                    **tc,
                )

            for bug in BUG_REPORTS:
                session.run(
                    """
                    MATCH (c:Component {name: $component})
                    CREATE (b:BugReport {
                        bug_id: $bug_id,
                        title: $title,
                        description: $description,
                        resolution: $resolution,
                        severity: $severity
                    })
                    CREATE (b)-[:AFFECTED]->(c)
                    """,
                    **bug,
                )

        return {
            "components": len(COMPONENTS),
            "dependencies": len(DEPENDENCIES),
            "requirements": len(REQUIREMENTS),
            "test_cases": len(TEST_CASES),
            "bug_reports": len(BUG_REPORTS),
        }
    finally:
        if owns_driver:
            active_driver.close()


if __name__ == "__main__":
    summary = seed_knowledge_graph()
    print("Neo4j Knowledge Graph seeded successfully:")
    for key, count in summary.items():
        print(f"  - {key}: {count}")

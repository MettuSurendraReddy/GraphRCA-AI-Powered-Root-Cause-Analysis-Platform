"""Programmatic Pytest runner that triggers GraphRAG RCA on test failures."""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from agent.rca_agent import RCAAgent
from graph.seed_graph import create_neo4j_driver
from pytest_plugin.rca_hook import RCAPytestPlugin, TestExecutionRecord


def update_test_statuses(driver: Any, records: list[TestExecutionRecord]) -> None:
    """Update TestCase last_status and last_run_at timestamps in Neo4j."""
    run_timestamp = datetime.now(timezone.utc).isoformat()
    query = """
    MERGE (t:TestCase {node_id: $node_id})
    ON CREATE SET t.name = $name, t.file_path = $file_path
    SET t.last_status = $status,
        t.last_run_at = $last_run_at,
        t.last_duration = $duration
    """
    with driver.session() as session:
        for rec in records:
            file_path = rec.node_id.split("::")[0]
            session.run(
                query,
                node_id=rec.node_id,
                name=rec.name,
                file_path=file_path,
                status=rec.status,
                last_run_at=run_timestamp,
                duration=rec.duration,
            )


def run_test_suite_and_analyze(
    test_path: str = "tests",
    json_mode: bool = False,
) -> dict[str, Any]:
    """Execute Pytest, update test statuses in Neo4j, and run Gemini RCA on failures."""
    plugin = RCAPytestPlugin()
    pytest_args = [test_path, "--tb=short"]
    pytest_args.append("-q" if json_mode else "-v")

    if json_mode:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            exit_code = pytest.main(pytest_args, plugins=[plugin])
    else:
        exit_code = pytest.main(pytest_args, plugins=[plugin])

    records = plugin.all_results
    failures = plugin.failed_tests
    analyses: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []

    driver = create_neo4j_driver()
    try:
        update_test_statuses(driver, records)
        if failures:
            with RCAAgent(driver=driver) as agent:
                for fail in failures:
                    try:
                        result = agent.analyze_failure(fail.node_id, fail.traceback)
                        analyses.append(result)
                    except Exception as exc:  # noqa: BLE001
                        errors.append({"test_node_id": fail.node_id, "error": str(exc)})
    finally:
        driver.close()

    return {
        "pytest_exit_code": int(exit_code),
        "total": len(records),
        "passed": sum(1 for r in records if r.status == "PASSED"),
        "failed": len(failures),
        "skipped": sum(1 for r in records if r.status == "SKIPPED"),
        "analyses_created": len(analyses),
        "analyses": analyses,
        "errors": errors,
    }


def _print_cli_summary(summary: dict[str, Any]) -> None:
    """Print a readable summary of the Pytest + GraphRCA run."""
    print("\n" + "=" * 68)
    print("GraphRCA Execution Summary")
    print("=" * 68)
    print(
        f"Total: {summary['total']} | Passed: {summary['passed']} | "
        f"Failed: {summary['failed']} | Skipped: {summary['skipped']} | "
        f"RCA Analyses Saved: {summary['analyses_created']}"
    )

    for item in summary["analyses"]:
        diag = item["diagnosis"]
        print("\n--- Failure Analysis ---")
        print(f"Test:               {diag['test_name']}")
        print(f"Affected Component: {diag['affected_component']}")
        print(f"Related Req:        {diag['related_requirement']}")
        print(f"Confidence:         {diag['confidence_score']:.2f}")
        print(f"Root Cause:         {diag['root_cause']}")
        print(f"Suggested Fix:      {diag['suggested_fix']}")
        print(f"Patch Hint:         {diag['code_patch_hint']}")

    for err in summary["errors"]:
        print(f"\n[ERROR] Failed to analyze {err['test_node_id']}: {err['error']}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Pytest and trigger GraphRCA on failures.")
    parser.add_argument("--tests", default="tests", help="Path to tests directory or file.")
    parser.add_argument("--json", action="store_true", help="Output structured JSON only.")
    args = parser.parse_args()

    summary = run_test_suite_and_analyze(test_path=args.tests, json_mode=args.json)
    if args.json:
        print(json.dumps(summary, indent=2))
    else:
        _print_cli_summary(summary)


if __name__ == "__main__":
    main()

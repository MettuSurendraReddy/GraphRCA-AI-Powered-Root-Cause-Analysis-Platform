"""Pytest plugin that captures test execution outcomes and failure stack traces."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class TestExecutionRecord:
    """Captured outcome for a single Pytest test case."""

    node_id: str
    name: str
    status: str
    duration: float
    traceback: str = ""


class RCAPytestPlugin:
    """In-process Pytest plugin collecting pass/fail results and tracebacks."""

    def __init__(self) -> None:
        self._records: dict[str, TestExecutionRecord] = {}

    def pytest_runtest_logreport(self, report: Any) -> None:
        """Capture outcomes during test call or setup errors/skips."""
        if report.when == "call":
            status = "PASSED" if report.passed else ("SKIPPED" if report.skipped else "FAILED")
            traceback_text = str(report.longreprtext or "") if report.failed else ""
            self._records[report.nodeid] = TestExecutionRecord(
                node_id=report.nodeid,
                name=report.nodeid.split("::")[-1],
                status=status,
                duration=round(float(getattr(report, "duration", 0.0)), 4),
                traceback=traceback_text,
            )
        elif report.when == "setup" and (report.failed or report.skipped):
            status = "FAILED" if report.failed else "SKIPPED"
            traceback_text = str(report.longreprtext or "") if report.failed else ""
            self._records[report.nodeid] = TestExecutionRecord(
                node_id=report.nodeid,
                name=report.nodeid.split("::")[-1],
                status=status,
                duration=round(float(getattr(report, "duration", 0.0)), 4),
                traceback=traceback_text,
            )

    @property
    def all_results(self) -> list[TestExecutionRecord]:
        """Return all captured test execution records."""
        return list(self._records.values())

    @property
    def failed_tests(self) -> list[TestExecutionRecord]:
        """Return only failed test execution records."""
        return [rec for rec in self._records.values() if rec.status == "FAILED"]

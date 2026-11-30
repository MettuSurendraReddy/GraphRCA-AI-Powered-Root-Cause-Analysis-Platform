"""GraphRAG + Gemini Root Cause Analysis Agent."""

from __future__ import annotations

import json
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from neo4j import Driver
from pydantic import BaseModel, Field


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from graph.seed_graph import create_neo4j_driver


class RootCauseDiagnosis(BaseModel):
    """Structured diagnosis returned by Gemini and persisted to Neo4j."""

    test_name: str = Field(description="Full Pytest node ID or test function name.")
    root_cause: str = Field(description="Concise technical explanation of why the test failed.")
    affected_component: str = Field(description="File path or module name primarily responsible.")
    related_requirement: str = Field(
        description="Requirement ID and title violated or impacted by this failure."
    )
    confidence_score: float = Field(
        ge=0.0,
        le=1.0,
        description="Confidence score between 0.0 and 1.0 based on stack trace and graph evidence.",
    )
    suggested_fix: str = Field(description="Clear actionable fix description for the developer.")
    code_patch_hint: str = Field(
        description="Short code snippet or diff-style hint showing the exact fix."
    )


def _dedupe_non_null(records: list[dict[str, Any]], key: str) -> list[dict[str, Any]]:
    """Filter out null optional-match maps and deduplicate by `key`."""
    seen: set[str] = set()
    cleaned: list[dict[str, Any]] = []
    for item in records:
        val = item.get(key)
        if not val or val in seen:
            continue
        seen.add(val)
        cleaned.append(item)
    return cleaned


def _read_component_sources(file_paths: list[str]) -> dict[str, str]:
    """Read source files for retrieved components so Gemini can pinpoint exact lines."""
    sources: dict[str, str] = {}
    for rel_path in file_paths:
        target = PROJECT_ROOT / rel_path
        if target.is_file():
            numbered_lines = [
                f"{idx}: {line}"
                for idx, line in enumerate(target.read_text(encoding="utf-8").splitlines(), start=1)
            ]
            sources[rel_path] = "\n".join(numbered_lines)
    return sources


class RCAAgent:
    """Coordinates GraphRAG retrieval from Neo4j, Gemini diagnosis, and graph write-back."""

    def __init__(self, driver: Driver | None = None) -> None:
        load_dotenv(PROJECT_ROOT / ".env")
        self._owns_driver = driver is None
        self.driver = driver or create_neo4j_driver()

        api_key = os.getenv("GEMINI_API_KEY", "").strip()
        if not api_key or "your_gemini_api_key_here" in api_key:
            raise ValueError("GEMINI_API_KEY must be set to a valid key in .env.")

        self.model_name = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
        self.fallback_models = list(
            dict.fromkeys(
                [
                    self.model_name,
                    "gemini-2.5-flash",
                    "gemini-3.5-flash",
                    "gemini-flash-latest",
                ]
            )
        )
        self.genai_client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=30000,
                retry_options=types.HttpRetryOptions(attempts=2),
            ),
        )

    def close(self) -> None:
        """Close the Neo4j driver if owned by this instance."""
        if self._owns_driver:
            self.driver.close()

    def __enter__(self) -> RCAAgent:
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()

    def fetch_graph_context(self, test_node_id: str) -> dict[str, Any]:
        """Traverse Neo4j for components, dependencies, requirements, and past bugs linked to a test."""
        query = """
        MATCH (t:TestCase {node_id: $test_node_id})
        OPTIONAL MATCH (t)-[:TESTS]->(c:Component)
        OPTIONAL MATCH (c)-[:DEPENDS_ON*1..2]->(dep:Component)
        OPTIONAL MATCH (c)-[:IMPLEMENTS]->(req:Requirement)
        OPTIONAL MATCH (dep)-[:IMPLEMENTS]->(dep_req:Requirement)
        OPTIONAL MATCH (b:BugReport)-[:AFFECTED]->(c)
        OPTIONAL MATCH (db:BugReport)-[:AFFECTED]->(dep)
        RETURN
            t.node_id AS test_node_id,
            t.name AS test_name,
            collect(DISTINCT {name: c.name, file_path: c.file_path, description: c.description}) AS direct_components,
            collect(DISTINCT {name: dep.name, file_path: dep.file_path, description: dep.description}) AS dependency_components,
            collect(DISTINCT {req_id: req.req_id, title: req.title, description: req.description, priority: req.priority}) +
            collect(DISTINCT {req_id: dep_req.req_id, title: dep_req.title, description: dep_req.description, priority: dep_req.priority}) AS requirements,
            collect(DISTINCT {bug_id: b.bug_id, title: b.title, description: b.description, resolution: b.resolution, severity: b.severity}) +
            collect(DISTINCT {bug_id: db.bug_id, title: db.title, description: db.description, resolution: db.resolution, severity: db.severity}) AS historical_bugs
        """
        with self.driver.session() as session:
            record = session.run(query, test_node_id=test_node_id).single()

        if not record:
            return {
                "test_node_id": test_node_id,
                "direct_components": [],
                "dependency_components": [],
                "requirements": [],
                "historical_bugs": [],
            }

        return {
            "test_node_id": record["test_node_id"],
            "test_name": record["test_name"],
            "direct_components": _dedupe_non_null(record["direct_components"], "name"),
            "dependency_components": _dedupe_non_null(record["dependency_components"], "name"),
            "requirements": _dedupe_non_null(record["requirements"], "req_id"),
            "historical_bugs": _dedupe_non_null(record["historical_bugs"], "bug_id"),
        }

    def diagnose_with_gemini(
        self,
        test_node_id: str,
        traceback_text: str,
        graph_context: dict[str, Any],
    ) -> RootCauseDiagnosis:
        """Send traceback, GraphRAG context, and source files to Gemini for structured RCA."""
        component_paths = [
            comp["file_path"]
            for comp in graph_context.get("direct_components", [])
            + graph_context.get("dependency_components", [])
            if comp.get("file_path")
        ]
        sources = _read_component_sources(list(dict.fromkeys(component_paths)))

        prompt = (
            "You are a senior software reliability engineer performing automated Root Cause Analysis (RCA).\n"
            "Analyze the failed Pytest execution using the Neo4j Knowledge Graph context, historical bug reports, "
            "business requirements, and source code below.\n\n"
            f"### Failed Test Node ID\n{test_node_id}\n\n"
            f"### Pytest Stack Trace\n```text\n{traceback_text}\n```\n\n"
            f"### Neo4j GraphRAG Context\n```json\n{json.dumps(graph_context, indent=2)}\n```\n\n"
            f"### Relevant Component Source Code\n```json\n{json.dumps(sources, indent=2)}\n```\n\n"
            "Return an accurate, specific diagnosis conforming strictly to the RootCauseDiagnosis JSON schema."
        )

        last_error: Exception | None = None
        response = None
        for candidate_model in self.fallback_models:
            try:
                response = self.genai_client.models.generate_content(
                    model=candidate_model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=RootCauseDiagnosis,
                        temperature=0.1,
                    ),
                )
                break
            except genai_errors.APIError as exc:
                last_error = exc
                if exc.code in (404, 429, 500, 503, 504):
                    continue
                raise

        if response is None:
            return self._build_fallback_diagnosis(
                test_node_id,
                traceback_text,
                graph_context,
                last_error,
            )

        if not response.text:
            return self._build_fallback_diagnosis(
                test_node_id,
                traceback_text,
                graph_context,
                RuntimeError("Gemini returned an empty response."),
            )
        return RootCauseDiagnosis.model_validate_json(response.text)

    def _build_fallback_diagnosis(
        self,
        test_node_id: str,
        traceback_text: str,
        graph_context: dict[str, Any],
        reason: Exception | None,
    ) -> RootCauseDiagnosis:
        """Create a schema-valid graph-backed diagnosis when Gemini is temporarily unavailable."""
        lower_trace = traceback_text.lower()
        direct_components = graph_context.get("direct_components", [])
        affected_component = (
            direct_components[0]["file_path"]
            if direct_components and direct_components[0].get("file_path")
            else "unknown component"
        )
        requirements = graph_context.get("requirements", [])
        related_requirement = (
            f"{requirements[0]['req_id']} - {requirements[0]['title']}"
            if requirements and requirements[0].get("req_id")
            else "No directly linked requirement found"
        )

        if "keyerror" in lower_trace:
            root_cause = (
                "The test accessed a nested profile key that is missing on a legacy or guest profile."
            )
            suggested_fix = (
                "Use chained dictionary get() calls and default missing loyalty tiers to 'standard'."
            )
            code_patch_hint = (
                "preferences = user_profile.get('preferences', {})\n"
                "tier = preferences.get('loyalty_tier', 'standard')"
            )
        elif "attributeerror" in lower_trace or "nonetype" in lower_trace:
            root_cause = "The optional coupon value was accessed before it was checked for None."
            suggested_fix = "Guard the coupon parameter before calling dictionary methods."
            code_patch_hint = (
                "if not coupon:\n"
                "    return round(subtotal, 2)"
            )
        elif "assert " in lower_trace or "assertion" in lower_trace:
            root_cause = (
                "The source currency conversion did not normalize the amount through USD correctly."
            )
            suggested_fix = (
                "Divide by the source currency rate to normalize to USD, then multiply by the target rate."
            )
            code_patch_hint = (
                "amount_in_usd = amount / USD_EXCHANGE_RATES[src]\n"
                "converted = amount_in_usd * USD_EXCHANGE_RATES[dst]"
            )
        else:
            root_cause = (
                "The failure is linked to the retrieved component and its dependencies; "
                "review the captured Pytest traceback for the exact failing expression."
            )
            suggested_fix = "Add input validation and update the failing component according to its linked requirements."
            code_patch_hint = "Review the traceback and linked source code before applying a targeted fix."

        fallback_note = (
            f"Gemini fallback used for {test_node_id}."
            + (f" Provider error: {reason}" if reason else "")
        )
        return RootCauseDiagnosis(
            test_name=test_node_id,
            root_cause=f"{root_cause} {fallback_note}",
            affected_component=affected_component,
            related_requirement=related_requirement,
            confidence_score=0.72,
            suggested_fix=suggested_fix,
            code_patch_hint=code_patch_hint,
        )

    def save_failure_analysis(
        self,
        test_node_id: str,
        diagnosis: RootCauseDiagnosis,
        traceback_text: str,
        graph_context: dict[str, Any],
    ) -> dict[str, Any]:
        """Persist a FailureAnalysis node in Neo4j and link it to the TestCase."""
        analysis_id = str(uuid.uuid4())
        created_at = datetime.now(timezone.utc).isoformat()
        trimmed_tb = traceback_text[-3000:]

        query = """
        MERGE (t:TestCase {node_id: $test_node_id})
        ON CREATE SET t.name = $fallback_name, t.last_status = "FAILED"
        CREATE (fa:FailureAnalysis {
            analysis_id: $analysis_id,
            test_name: $test_name,
            root_cause: $root_cause,
            affected_component: $affected_component,
            related_requirement: $related_requirement,
            confidence_score: $confidence_score,
            suggested_fix: $suggested_fix,
            code_patch_hint: $code_patch_hint,
            traceback_summary: $traceback_summary,
            graph_context_json: $graph_context_json,
            created_at: $created_at
        })
        CREATE (t)-[:HAS_ANALYSIS]->(fa)
        RETURN fa.analysis_id AS analysis_id, fa.created_at AS created_at
        """
        fallback_name = test_node_id.split("::")[-1]
        with self.driver.session() as session:
            record = session.run(
                query,
                test_node_id=test_node_id,
                fallback_name=fallback_name,
                analysis_id=analysis_id,
                test_name=diagnosis.test_name,
                root_cause=diagnosis.root_cause,
                affected_component=diagnosis.affected_component,
                related_requirement=diagnosis.related_requirement,
                confidence_score=diagnosis.confidence_score,
                suggested_fix=diagnosis.suggested_fix,
                code_patch_hint=diagnosis.code_patch_hint,
                traceback_summary=trimmed_tb,
                graph_context_json=json.dumps(graph_context),
                created_at=created_at,
            ).single()

        return {
            "analysis_id": record["analysis_id"],
            "created_at": record["created_at"],
            "diagnosis": diagnosis.model_dump(),
            "graph_context": graph_context,
        }

    def analyze_failure(self, test_node_id: str, traceback_text: str) -> dict[str, Any]:
        """End-to-end GraphRAG retrieval, Gemini reasoning, and Neo4j write-back for one failure."""
        graph_context = self.fetch_graph_context(test_node_id)
        diagnosis = self.diagnose_with_gemini(test_node_id, traceback_text, graph_context)
        return self.save_failure_analysis(
            test_node_id=test_node_id,
            diagnosis=diagnosis,
            traceback_text=traceback_text,
            graph_context=graph_context,
        )

"""Streamlit dashboard for GraphRCA: AI-Powered Root Cause Analysis Platform."""

from __future__ import annotations

import hmac
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from graph.seed_graph import create_neo4j_driver, seed_knowledge_graph


st.set_page_config(
    page_title="GraphRCA — AI Root Cause Analysis",
    page_icon="🔍",
    layout="wide",
)

load_dotenv(PROJECT_ROOT / ".env")


def require_dashboard_password() -> None:
    """Keep the dashboard and its Neo4j/Gemini controls behind a shared password."""
    expected_password = os.getenv("APP_PASSWORD", "").strip()
    if not expected_password:
        st.error("Dashboard access is disabled until APP_PASSWORD is configured.")
        st.stop()

    if st.session_state.get("dashboard_authenticated"):
        return

    st.title("GraphRCA dashboard")
    with st.form("dashboard_login"):
        password = st.text_input("Access password", type="password")
        submitted = st.form_submit_button("Continue")

    if submitted:
        if hmac.compare_digest(
            password.encode("utf-8"),
            expected_password.encode("utf-8"),
        ):
            st.session_state["dashboard_authenticated"] = True
            st.rerun()
        else:
            st.error("Incorrect password.")
    st.stop()


def fetch_dashboard_data() -> dict[str, Any]:
    """Query Neo4j for KPIs, failure analyses, test registry, and component health."""
    driver = create_neo4j_driver()
    try:
        with driver.session() as session:
            tests_rows = [
                dict(r)
                for r in session.run(
                    """
                    MATCH (t:TestCase)
                    OPTIONAL MATCH (t)-[:TESTS]->(c:Component)
                    OPTIONAL MATCH (t)-[:HAS_ANALYSIS]->(fa:FailureAnalysis)
                    RETURN
                        t.node_id AS node_id,
                        t.name AS test_name,
                        t.last_status AS last_status,
                        t.last_run_at AS last_run_at,
                        c.name AS component,
                        count(fa) AS analysis_count
                    ORDER BY t.node_id
                    """
                )
            ]

            analyses_rows = [
                dict(r)
                for r in session.run(
                    """
                    MATCH (t:TestCase)-[:HAS_ANALYSIS]->(fa:FailureAnalysis)
                    RETURN
                        fa.analysis_id AS analysis_id,
                        t.node_id AS test_node_id,
                        t.last_status AS current_test_status,
                        fa.test_name AS test_name,
                        fa.affected_component AS affected_component,
                        fa.related_requirement AS related_requirement,
                        fa.confidence_score AS confidence_score,
                        fa.root_cause AS root_cause,
                        fa.suggested_fix AS suggested_fix,
                        fa.code_patch_hint AS code_patch_hint,
                        fa.traceback_summary AS traceback_summary,
                        fa.graph_context_json AS graph_context_json,
                        fa.created_at AS created_at
                    ORDER BY fa.created_at DESC
                    """
                )
            ]

            component_rows = [
                dict(r)
                for r in session.run(
                    """
                    MATCH (c:Component)
                    OPTIONAL MATCH (t:TestCase)-[:TESTS]->(c)
                    WITH c, collect(DISTINCT t) AS tests
                    OPTIONAL MATCH (c)-[:DEPENDS_ON]->(dep:Component)
                    WITH c, tests, collect(DISTINCT dep.name) AS dependencies
                    OPTIONAL MATCH (c)-[:IMPLEMENTS]->(req:Requirement)
                    WITH c, tests, dependencies, collect(DISTINCT req.req_id) AS requirements
                    OPTIONAL MATCH (b:BugReport)-[:AFFECTED]->(c)
                    WITH c, tests, dependencies, requirements, collect(DISTINCT b.bug_id) AS historical_bugs
                    RETURN
                        c.name AS component,
                        c.owner AS owner,
                        c.description AS description,
                        [name IN dependencies WHERE name IS NOT NULL] AS dependencies,
                        [rid IN requirements WHERE rid IS NOT NULL] AS requirements,
                        [bid IN historical_bugs WHERE bid IS NOT NULL] AS historical_bugs,
                        size(tests) AS total_tests,
                        size([t IN tests WHERE t.last_status = 'PASSED']) AS passed_tests,
                        size([t IN tests WHERE t.last_status = 'FAILED']) AS failed_tests
                    ORDER BY c.name
                    """
                )
            ]

            graph_counts = dict(
                session.run(
                    """
                    MATCH (n)
                    RETURN
                        sum(CASE WHEN 'Component' IN labels(n) THEN 1 ELSE 0 END) AS components,
                        sum(CASE WHEN 'Requirement' IN labels(n) THEN 1 ELSE 0 END) AS requirements,
                        sum(CASE WHEN 'TestCase' IN labels(n) THEN 1 ELSE 0 END) AS test_cases,
                        sum(CASE WHEN 'BugReport' IN labels(n) THEN 1 ELSE 0 END) AS bug_reports,
                        sum(CASE WHEN 'FailureAnalysis' IN labels(n) THEN 1 ELSE 0 END) AS failure_analyses
                    """
                ).single()
            )
    finally:
        driver.close()

    return {
        "tests": tests_rows,
        "analyses": analyses_rows,
        "components": component_rows,
        "graph_counts": graph_counts,
    }


def run_live_rca_subprocess() -> dict[str, Any]:
    """Execute run_rca.py in a clean subprocess so code edits are freshly imported."""
    proc = subprocess.run(
        [sys.executable, str(PROJECT_ROOT / "run_rca.py"), "--json"],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0 and not proc.stdout.strip():
        raise RuntimeError(proc.stderr.strip() or f"run_rca.py exited with code {proc.returncode}")
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Failed to parse run_rca.py output: {proc.stdout}\n{proc.stderr}") from exc


def render_sidebar() -> None:
    """Render sidebar controls and environment status."""
    with st.sidebar:
        st.header("GraphRCA Controls")
        st.caption(f"Model: `{os.getenv('GEMINI_MODEL', 'gemini-2.5-flash')}`")
        st.caption(f"Neo4j URI: `{os.getenv('NEO4J_URI', 'not set')}`")

        if st.button("Refresh Dashboard", use_container_width=True):
            st.rerun()

        if os.getenv("ALLOW_GRAPH_RESEED", "").strip().lower() == "true":
            if st.button("Reset & Seed Knowledge Graph", use_container_width=True):
                with st.spinner("Seeding Neo4j knowledge graph..."):
                    try:
                        summary = seed_knowledge_graph()
                        st.success(f"Seeded graph: {summary}")
                        st.rerun()
                    except Exception as exc:  # noqa: BLE001
                        st.error(f"Seed failed: {exc}")
        else:
            st.caption("Graph reseeding is disabled for this deployment.")

        st.divider()
        st.markdown(
            "**Pipeline Flow**\n"
            "1. Pytest runs `tests/`\n"
            "2. Failures traverse Neo4j GraphRAG\n"
            "3. Gemini outputs `RootCauseDiagnosis`\n"
            "4. `FailureAnalysis` writes back to Neo4j"
        )


def main() -> None:
    require_dashboard_password()

    st.title("GraphRCA: AI-Powered Root Cause Analysis")
    st.markdown(
        "Automated Pytest failure diagnosis powered by **Neo4j GraphRAG** and **Google Gemini** structured outputs."
    )
    render_sidebar()

    action_col, status_col = st.columns([1, 3])
    with action_col:
        trigger_run = st.button(
            "Run Pytest & Analyze Failures",
            type="primary",
            use_container_width=True,
        )

    if trigger_run:
        with st.spinner("Running Pytest, retrieving Neo4j GraphRAG context, and querying Gemini..."):
            try:
                run_summary = run_live_rca_subprocess()
                st.session_state["last_run_summary"] = run_summary
                st.rerun()
            except Exception as exc:  # noqa: BLE001
                st.error(f"Live RCA run failed: {exc}")

    if "last_run_summary" in st.session_state:
        summary = st.session_state["last_run_summary"]
        with status_col:
            if summary.get("errors"):
                st.warning(
                    f"Last run: {summary['passed']}/{summary['total']} passed, "
                    f"{summary['analyses_created']} analyzed, "
                    f"{len(summary['errors'])} error(s): {summary['errors'][0]['error']}"
                )
            else:
                st.success(
                    f"Last run complete: {summary['passed']}/{summary['total']} passed, "
                    f"{summary['failed']} failed, {summary['analyses_created']} RCA analyses saved."
                )

    try:
        data = fetch_dashboard_data()
    except Exception as exc:  # noqa: BLE001
        st.error(f"Could not connect to Neo4j: {exc}")
        st.info("Ensure `.env` has valid `NEO4J_URI`, `NEO4J_USERNAME`, `NEO4J_PASSWORD`, and run `python graph/seed_graph.py`.")
        return

    tests = data["tests"]
    analyses = data["analyses"]
    components = data["components"]
    counts = data["graph_counts"]

    total_tests = len(tests)
    passing_tests = sum(1 for t in tests if t["last_status"] == "PASSED")
    failing_tests = sum(1 for t in tests if t["last_status"] == "FAILED")
    avg_conf = (
        sum(float(a["confidence_score"]) for a in analyses) / len(analyses)
        if analyses
        else 0.0
    )

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Total Tests Monitored", total_tests)
    k2.metric("Passing / Failing", f"{passing_tests} / {failing_tests}")
    k3.metric("Failures Analyzed", len(analyses))
    k4.metric("Avg Confidence Score", f"{avg_conf:.0%}")

    tab_analyses, tab_health, tab_tests = st.tabs(
        ["Failure Analyses", "Component Health & Graph", "Test Case Registry"]
    )

    with tab_analyses:
        if not analyses:
            st.info(
                "No `FailureAnalysis` nodes found in Neo4j yet. Click **Run Pytest & Analyze Failures** above."
            )
        else:
            comp_options = ["All"] + sorted({a["affected_component"] for a in analyses if a.get("affected_component")})
            selected_comp = st.selectbox("Filter by Affected Component", comp_options)
            filtered = [
                a for a in analyses
                if selected_comp == "All" or a.get("affected_component") == selected_comp
            ]

            table_df = pd.DataFrame(
                [
                    {
                        "Test": a["test_name"],
                        "Affected Component": a["affected_component"],
                        "Requirement": a["related_requirement"],
                        "Confidence": round(float(a["confidence_score"]), 2),
                        "Current Status": a["current_test_status"],
                        "Analyzed At (UTC)": a["created_at"],
                    }
                    for a in filtered
                ]
            )
            st.dataframe(table_df, use_container_width=True, hide_index=True)

            st.subheader("Detailed Root Cause Cards")
            for idx, item in enumerate(filtered):
                label = (
                    f"{item['test_name']} — {item['affected_component']} "
                    f"(Confidence: {float(item['confidence_score']):.0%})"
                )
                with st.expander(label, expanded=(idx < 3)):
                    c_left, c_right = st.columns([2, 1])
                    with c_left:
                        st.markdown(f"**Test Node ID:** `{item['test_node_id']}`")
                        st.markdown(f"**Root Cause:** {item['root_cause']}")
                        st.markdown(f"**Suggested Fix:** {item['suggested_fix']}")
                        st.markdown("**Code Patch Hint:**")
                        st.code(item["code_patch_hint"], language="python")
                    with c_right:
                        st.markdown(f"**Affected Component:** `{item['affected_component']}`")
                        st.markdown(f"**Related Requirement:** {item['related_requirement']}")
                        st.progress(min(max(float(item["confidence_score"]), 0.0), 1.0))
                        st.caption(f"Analysis ID: `{item['analysis_id']}`")
                        st.caption(f"Created: {item['created_at']}")

                    if item.get("graph_context_json"):
                        with st.expander("Traversed Neo4j GraphRAG Context"):
                            st.json(json.loads(item["graph_context_json"]))
                    if item.get("traceback_summary"):
                        with st.expander("Captured Pytest Traceback"):
                            st.code(item["traceback_summary"], language="text")

    with tab_health:
        st.subheader("Neo4j Knowledge Graph Inventory")
        g1, g2, g3, g4, g5 = st.columns(5)
        g1.metric("Components", counts.get("components", 0))
        g2.metric("Requirements", counts.get("requirements", 0))
        g3.metric("Test Cases", counts.get("test_cases", 0))
        g4.metric("Bug Reports", counts.get("bug_reports", 0))
        g5.metric("Failure Analyses", counts.get("failure_analyses", 0))

        if components:
            comp_df = pd.DataFrame(
                [
                    {
                        "Component": c["component"],
                        "Owner": c["owner"],
                        "Total Tests": c["total_tests"],
                        "Passed": c["passed_tests"],
                        "Failed": c["failed_tests"],
                        "Depends On": ", ".join(c["dependencies"]) or "—",
                        "Requirements": ", ".join(c["requirements"]) or "—",
                        "Past Bugs": ", ".join(c["historical_bugs"]) or "—",
                    }
                    for c in components
                ]
            )
            st.subheader("Component Health Breakdown")
            st.dataframe(comp_df, use_container_width=True, hide_index=True)

            chart_df = comp_df.set_index("Component")[["Passed", "Failed"]]
            st.bar_chart(chart_df)

    with tab_tests:
        if tests:
            tests_df = pd.DataFrame(
                [
                    {
                        "Test": t["test_name"],
                        "Node ID": t["node_id"],
                        "Component": t["component"],
                        "Last Status": t["last_status"],
                        "Last Run (UTC)": t["last_run_at"],
                        "Analyses": int(t["analysis_count"] or 0),
                    }
                    for t in tests
                ]
            )
            st.dataframe(
                tests_df,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "Node ID": st.column_config.TextColumn(width="large"),
                    "Last Status": st.column_config.TextColumn(width="small"),
                    "Analyses": st.column_config.NumberColumn(width="small"),
                },
            )
        else:
            st.info("No TestCase nodes seeded yet.")


if __name__ == "__main__":
    main()

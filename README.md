# GraphRCA: AI-Powered Root Cause Analysis Platform

GraphRCA combines a **Neo4j Knowledge Graph (GraphRAG)** with **Google Gemini** (`gemini-2.5-flash` structured outputs) and **Pytest** to automatically diagnose failing tests, explain business requirement impact, and persist historical failure analyses back into Neo4j with a live **Streamlit** dashboard.

If Gemini is temporarily unavailable or rate-limited, the agent uses a schema-valid, graph-backed fallback diagnosis so Neo4j write-back still completes.

## Live Demo

The password-protected dashboard is deployed on Render: [Open GraphRCA](https://graphrca-ai-powered-root-cause-analysis.onrender.com).

![GraphRCA Streamlit dashboard showing test results, RCA metrics, and analysis history](docs/images/graphrca-dashboard.png)

### Demo walkthrough

1. Open the dashboard and enter the access password configured for the deployment. Do not publish or share the password.
2. Select **Run Pytest & Analyze Failures** to execute the sample test suite.
3. Review the run summary and KPIs. The three seeded sample defects are intentional and demonstrate failure capture; analysis records accumulate across runs.
4. Open **Failure Analyses** to inspect diagnoses, suggested fixes, tracebacks, and retrieved graph context. Use **Component Health & Graph** and **Test Case Registry** to explore the graph inventory and test statuses.

Gemini may be temporarily unavailable or rate-limited; in that case, the app labels its fallback diagnosis in the root-cause explanation.

## Architecture

1. **Sample E-Commerce App (`sample_app/`)**: Multi-module service (`auth.py`, `cart.py`, `payment.py`) with cross-module dependencies and 3 intentional subtle bugs:
   - `auth.py`: Missing nested `"preferences"` key lookup (`KeyError`) on legacy profiles.
   - `cart.py`: Null-check failure (`AttributeError`) when `coupon=None`.
   - `payment.py`: Inverted currency conversion arithmetic (`EUR -> USD`).
2. **Pytest Suite & Hook (`tests/`, `pytest_plugin/rca_hook.py`, `run_rca.py`)**: Runs tests programmatically, captures failing test node IDs and stack traces, updates `TestCase` statuses in Neo4j, and triggers the RCA agent.
3. **Knowledge Graph (`graph/seed_graph.py`)**: Models `Component`, `Requirement`, `TestCase`, and historical `BugReport` nodes and their `TESTS`, `IMPLEMENTS`, `DEPENDS_ON`, and `AFFECTED` relationships in Neo4j AuraDB.
4. **GraphRAG + Gemini Engine (`agent/rca_agent.py`)**: Traverses Neo4j around each failing test, calls Gemini with a strict Pydantic `RootCauseDiagnosis` schema, and writes `(:FailureAnalysis)` nodes back via `(:TestCase)-[:HAS_ANALYSIS]->(:FailureAnalysis)`.
5. **Streamlit Dashboard (`dashboard.py`)**: Displays real-time KPIs, a live `"Run Pytest & Analyze Failures"` trigger, detailed diagnosis cards, and component health charts.

## Setup

### 1. Create and activate a virtual environment
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Configure `.env`
Copy `.env.example` to `.env` (if not already created) and populate your real credentials:
```env
NEO4J_URI=neo4j+s://<your-instance-id>.databases.neo4j.io
NEO4J_USERNAME=<your-neo4j-username>
NEO4J_PASSWORD=<your-neo4j-password>
GEMINI_API_KEY=<your-gemini-api-key>
GEMINI_MODEL=gemini-2.5-flash
APP_PASSWORD=<a-long-random-dashboard-password>
ALLOW_GRAPH_RESEED=false
```

The dashboard stays locked until `APP_PASSWORD` is configured. Graph reseeding is disabled by default; when enabled, it only removes GraphRCA's seeded records and related analyses, not every node in the Neo4j database.

## Running GraphRCA

1. **Seed the Neo4j Knowledge Graph:**
   ```powershell
   python graph/seed_graph.py
   ```
2. **Run Pytest & Automated GraphRAG RCA:**
   ```powershell
   python run_rca.py
   ```
3. **Launch the Streamlit Dashboard:**
   ```powershell
   streamlit run dashboard.py
   ```

## Deploying a password-protected demo on Render

1. Create a Render **Web Service** from the GitHub repository.
2. Set the build command to `pip install -r requirements.txt`.
3. Set the start command to `streamlit run dashboard.py --server.address 0.0.0.0 --server.port $PORT`.
4. Add `NEO4J_URI`, `NEO4J_USERNAME`, `NEO4J_PASSWORD`, `GEMINI_API_KEY`, `GEMINI_MODEL`, and a strong `APP_PASSWORD` in Render's environment settings. Do not upload `.env`.
5. Keep `ALLOW_GRAPH_RESEED` unset or set it to `false` for the deployed app. Seed the graph separately when needed.
6. Configure Neo4j Aura network access to permit connections from the deployed service.

The shared dashboard password is a lightweight gate for a demo, not a substitute for user accounts or enterprise authentication.

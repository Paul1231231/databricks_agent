# Databricks BOM Agent

A Bill of Materials (BOM) assistant backed by Databricks SQL and Databricks Model Serving. It combines a LangGraph question-answering workflow and a Streamlit web interface with deterministic, read-only SQL execution—ensuring part numbers, part classifications, and impact results come directly from the data warehouse rather than LLM guesswork.

## Key Capabilities

- **Browser UI (`app.py`)**: A Streamlit interface featuring a **BOM Assistant** chatbot on the main page (supporting local demo data and live Databricks execution) plus 4 model-scoped dashboards: **Model**, **Supplier**, **Component**, and **Cost Simulation** (categorized tariff/cost shock analysis).
- **Interactive CLI (`databricks_agent.main`)**: A LangGraph-powered natural-language question loop.
- **Warehouse-Verified & Read-Only**: Part numbers are matched against the warehouse before any analysis runs, `DatabricksSQLClient` restricts execution to read-only `SELECT` / `WITH` / `SHOW` / `DESCRIBE` statements with bound parameters, and the LLM never generates SQL.
- **Fuzzy Part-Number Resolution *(Prototype)***: An experimental fallback that detects missing or mistyped part numbers and suggests close matches before retrying. Because this feature is still a prototype, you can bypass it in the CLI with `--skip-check-typo`.

## Workflow

```mermaid
flowchart TD
    question([User question]) --> identify

    subgraph confirmPart [1. Confirm Part Number]
        identify[identify_part]
        check[check_part_exists]
        fuzzy["Fuzzy Part-Number Resolution<br/>(Prototype — skipped with --skip-check-typo)"]
    end

    subgraph fixedQuery [2. Execute Fixed Analysis]
        match[match_usecase]
        query[run_fixed_query]
    end

    identify -->|exact part token extracted| check
    identify -->|no part number found| answer[compose_answer]
    check -->|found, type resolved by warehouse| match
    check -->|not found| fuzzy
    check -->|lookup error| answer
    fuzzy -->|user re-enters part number| identify
    fuzzy -->|max attempts reached or skipped| answer
    match -->|model: bom_explosion, customer_impact| query
    match -->|assembly: bom_explosion, model_impact, customer_impact| query
    match -->|component: component_impact, model_impact, supplier_impact, customer_impact| query
    match -->|unsupported| answer
    query --> answer
    answer --> done([Answer])
```

### Supported Analyses by Part Type

| Confirmed Part Type | Available Analyses |
| --- | --- |
| `model` | `bom_explosion`, `customer_impact` |
| `assembly` | `bom_explosion`, `model_impact`, `customer_impact` |
| `component` | `component_impact`, `model_impact`, `supplier_impact`, `customer_impact` |

A `model` part cannot trigger a `component` query. Allowed mappings are enforced in `USECASES_BY_PART_TYPE` ([state.py](src/databricks_agent/agent/graph/state.py)) and validated again in [run_fixed_query.py](src/databricks_agent/agent/nodes/run_fixed_query.py).

## Project Structure

```text
databricks_agent/
├── app.py                                  # Streamlit web UI (BOM Assistant chat & 4 dashboards)
├── pyproject.toml                          # Dependencies and project metadata
├── .env.example                            # Environment variable template
├── LLM.txt                                 # Databricks CLI OAuth token notes
├── .github/workflows/pytest.yml            # CI workflow running pytest on PRs and main
├── tests/
│   └── test_workflow.py                    # Graph routing and guardrail unit tests
└── src/
    └── databricks_agent/
        ├── main.py                         # CLI entry loop (supports --skip-check-typo)
        ├── agent/
        │   ├── graph/
        │   │   ├── state.py                # AgentState and allowed use-case mappings
        │   │   └── workflow.py             # Compiled LangGraph workflow
        │   └── nodes/
        │       ├── identify_part.py        # Extracts exact part number token from input
        │       ├── check_part_exists.py    # Verifies part existence and type in Databricks
        │       ├── suggest_part.py         # Prototype fuzzy part-number resolution & retry
        │       ├── match_usecase.py        # Maps question to an allowed fixed analysis
        │       ├── run_fixed_query.py      # Executes parameterized read-only SQL
        │       └── compose_answer.py       # Formats warehouse rows into a concise answer
        ├── config/
        │   └── settings.py                 # Pydantic settings loaded from .env
        └── integrations/
            ├── databricks/
            │   ├── llm.py                  # Databricks Model Serving / AI Gateway client
            │   └── sql_client.py           # Read-only Databricks SQL Warehouse client
            └── neo4j/
                └── connector.py            # Reserved for future graph-based BOM traversal
```

## Setup

### Prerequisites

- Python and [`uv`](https://docs.astral.sh/uv/)
- Access to a Databricks workspace, SQL Warehouse, and Model Serving endpoint (read-only permissions on the target catalog and schema are sufficient)

### Installation

Login to Databricks in terminal   # Please reference LLM.txt

```bash
uv sync
cp .env.example .env
```

Fill in `.env` with your workspace details (never commit `.env`):

| Variable | Purpose |
| --- | --- |
| `DATABRICKS_HOST` | Databricks workspace URL |
| `DATABRICKS_TOKEN` | Personal access token or CLI OAuth token (see [LLM.txt](LLM.txt)) |
| `DATABRICKS_HTTP_PATH` | SQL Warehouse HTTP path |
| `DATABRICKS_CATALOG` | Unity Catalog name containing BOM tables |
| `DATABRICKS_SCHEMA` | Schema name containing BOM tables |
| `DATABRICKS_LLM_ENDPOINT` | Databricks Model Serving / AI Gateway endpoint |

Optional Neo4j settings (`NEO4J_ENABLED`, `NEO4J_URI`, `NEO4J_USERNAME`, `NEO4J_PASSWORD`, `NEO4J_DATABASE`) are reserved for future graph integration and disabled by default.

## Usage

### Streamlit Web App

```bash
uv run streamlit run app.py
```

### CLI Agent

Run with the prototype fuzzy part-number resolution enabled:

```bash
uv run python -m databricks_agent.main
```

Run with the prototype fuzzy part-number resolution skipped:

```bash
uv run python -m databricks_agent.main --skip-check-typo
```

## Testing & Linting

```bash
uv run pytest
uv run ruff check .
```

GitHub Actions ([pytest.yml](.github/workflows/pytest.yml)) automatically runs `uv run pytest` on pull requests into `main` and pushes to `main`.

## Current Limitations & Roadmap

- **Fuzzy Part-Number Resolution *(Prototype)***: Currently a prototype fallback; needs a connected Databricks Vector Search index (or warehouse fuzzy-matching query) for production similarity suggestions.
- **Warehouse Queries**: Populate the parameterized `SELECT` queries in [run_fixed_query.py](src/databricks_agent/agent/nodes/run_fixed_query.py) (including multi-level recursive CTEs or Neo4j traversal for `bom_explosion` / `model_impact`) and the dashboard loaders in [app.py](app.py) for your environment's schema.
- **Package Entrypoint**: Point the `databricks-agent` console script in [pyproject.toml](pyproject.toml) to `databricks_agent.main:main`.

## AI Agent Roadmap

| Phase | Description | Typical Frameworks / Tools |
|---------|---------|---------|
| **1. AI Assistant** | AI answers questions and generates content but cannot take actions. | ChatGPT, Microsoft Copilot, Claude, Gemini, RAG |
| **2. AI Automation** | AI follows predefined workflows and business rules to automate repetitive tasks. | LangGraph, Copilot Studio, Power Automate, Airflow |
| **3. Tool-Calling Agent** | AI dynamically selects and uses tools, APIs, and databases to complete user requests. | LangGraph, OpenAI Function Calling, Semantic Kernel, CrewAI |
| **4. Autonomous Agent** | AI independently plans and executes multi-step tasks to achieve a business objective. | LangGraph, AutoGen, OpenAI Agents SDK, Semantic Kernel |
| **5. Multi-Agent System** | Multiple specialized agents collaborate to solve complex business problems. | LangGraph Multi-Agent, AutoGen, CrewAI, Microsoft Copilot Studio |

### Suggested Enterprise Adoption Path

1. **AI Assistant** → Internal knowledge chatbot
2. **AI Automation** → Fixed reporting and data extraction
3. **Tool-Calling Agent** → Self-service business analytics
4. **Autonomous Agent** → Investigation and recommendation workflows
5. **Multi-Agent System** → Cross-functional business processes

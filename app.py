"""BOM assistant and impact dashboards in Streamlit.

Main page:
- Chatbot-style BOM assistant (supports local demo mode and live LangGraph mode).

Dashboard pages (scoped to a selected finished model):
1. Model      — Model BOM impact, sub-assembly/category breakdown, and customer exposure.
2. Supplier   — Supplier concentration, regional split, and single-source risk.
3. Component  — Filterable component breakdown, cost drivers, and lead times.
4. Cost Simulation — Categorized tariff/cost shock simulator (e.g., China +30%).

Run from the project folder:

    uv run streamlit run app.py
"""

import re
from contextlib import contextmanager
from difflib import get_close_matches
from typing import Any

import pandas as pd
import streamlit as st

from databricks_agent.agent.graph.state import USECASES_BY_PART_TYPE, PartType, Usecase
from databricks_agent.agent.nodes.identify_part import _span_in_question
from databricks_agent.agent.nodes.match_usecase import USECASE_DESCRIPTIONS

# ---------------------------------------------------------------------------
# Sample BOM data for UI demos and offline walkthroughs
# ---------------------------------------------------------------------------

MODEL_CATALOG: dict[str, dict[str, Any]] = {
    "EV-CTRL-500": {
        "name": "EV Powertrain Controller Gen-3",
        "annual_volume": 25_000,
        "target_bom_cost": 410.00,
        "customers": [
            {"customer": "Apex Mobility", "region": "North America", "annual_units": 12_000, "share_pct": 48},
            {"customer": "Nordic Drive AB", "region": "Europe", "annual_units": 8_000, "share_pct": 32},
            {"customer": "Pacific Fleet Motors", "region": "APAC", "annual_units": 5_000, "share_pct": 20},
        ],
        "bom": [
            {
                "sub_assembly": "ASM-MCU-10",
                "component_id": "CMP-MCU-01",
                "description": "32-bit Automotive Safety MCU",
                "category": "Semiconductors",
                "supplier": "SiliconCore Taiwan",
                "country": "Taiwan",
                "qty": 1,
                "unit_cost": 68.50,
                "lead_time_days": 84,
                "single_source": True,
                "criticality": "High",
            },
            {
                "sub_assembly": "ASM-MCU-10",
                "component_id": "CMP-PCB-08",
                "description": "8-Layer Rigid-Flex Main PCB",
                "category": "PCBs",
                "supplier": "Shenzhen Precision Circuits",
                "country": "China",
                "qty": 1,
                "unit_cost": 42.00,
                "lead_time_days": 35,
                "single_source": False,
                "criticality": "Medium",
            },
            {
                "sub_assembly": "ASM-PWR-20",
                "component_id": "CMP-IGBT-09",
                "description": "650V SiC Power MOSFET Module",
                "category": "Semiconductors",
                "supplier": "RheinSemi GmbH",
                "country": "Germany",
                "qty": 2,
                "unit_cost": 54.00,
                "lead_time_days": 70,
                "single_source": True,
                "criticality": "High",
            },
            {
                "sub_assembly": "ASM-PWR-20",
                "component_id": "CMP-CAP-44",
                "description": "High-Temp DC-Link Film Capacitor",
                "category": "Passives",
                "supplier": "Dongguan CapTech",
                "country": "China",
                "qty": 4,
                "unit_cost": 9.25,
                "lead_time_days": 28,
                "single_source": False,
                "criticality": "Medium",
            },
            {
                "sub_assembly": "ASM-PWR-20",
                "component_id": "CMP-IND-12",
                "description": "Toroidal Power Choke Inductor",
                "category": "Passives",
                "supplier": "Suzhou Magnetics",
                "country": "China",
                "qty": 2,
                "unit_cost": 14.50,
                "lead_time_days": 30,
                "single_source": True,
                "criticality": "High",
            },
            {
                "sub_assembly": "ASM-HSG-30",
                "component_id": "CMP-ALU-03",
                "description": "Die-Cast Aluminum Thermal Housing",
                "category": "Mechanicals",
                "supplier": "Ningbo Alloy Works",
                "country": "China",
                "qty": 1,
                "unit_cost": 58.00,
                "lead_time_days": 42,
                "single_source": False,
                "criticality": "Medium",
            },
            {
                "sub_assembly": "ASM-HSG-30",
                "component_id": "CMP-CON-19",
                "description": "IP68 High-Voltage Harness Header",
                "category": "Connectors",
                "supplier": "Monterrey Interconnect",
                "country": "Mexico",
                "qty": 2,
                "unit_cost": 16.00,
                "lead_time_days": 21,
                "single_source": False,
                "criticality": "Low",
            },
            {
                "sub_assembly": "ASM-HSG-30",
                "component_id": "CMP-SEAL-07",
                "description": "Fluorosilicone EMI Gasket Kit",
                "category": "Mechanicals",
                "supplier": "Midwest Polymer Corp",
                "country": "USA",
                "qty": 1,
                "unit_cost": 12.50,
                "lead_time_days": 14,
                "single_source": False,
                "criticality": "Low",
            },
        ],
    },
    "PWR-INV-900": {
        "name": "800V Traction Inverter",
        "annual_volume": 12_000,
        "target_bom_cost": 790.00,
        "customers": [
            {"customer": "Apex Mobility", "region": "North America", "annual_units": 7_200, "share_pct": 60},
            {"customer": "VoltTrans Logistics", "region": "Europe", "annual_units": 4_800, "share_pct": 40},
        ],
        "bom": [
            {
                "sub_assembly": "ASM-SIC-01",
                "component_id": "CMP-IGBT-09",
                "description": "650V SiC Power MOSFET Module",
                "category": "Semiconductors",
                "supplier": "RheinSemi GmbH",
                "country": "Germany",
                "qty": 6,
                "unit_cost": 54.00,
                "lead_time_days": 70,
                "single_source": True,
                "criticality": "High",
            },
            {
                "sub_assembly": "ASM-GATE-02",
                "component_id": "CMP-DRV-15",
                "description": "Isolated Dual-Channel Gate Driver IC",
                "category": "Semiconductors",
                "supplier": "SiliconCore Taiwan",
                "country": "Taiwan",
                "qty": 3,
                "unit_cost": 22.00,
                "lead_time_days": 63,
                "single_source": True,
                "criticality": "High",
            },
            {
                "sub_assembly": "ASM-GATE-02",
                "component_id": "CMP-PCB-22",
                "description": "Heavy-Copper Gate Driver PCB",
                "category": "PCBs",
                "supplier": "Shenzhen Precision Circuits",
                "country": "China",
                "qty": 1,
                "unit_cost": 76.00,
                "lead_time_days": 38,
                "single_source": False,
                "criticality": "Medium",
            },
            {
                "sub_assembly": "ASM-BUS-03",
                "component_id": "CMP-BUS-04",
                "description": "Laminated Copper DC Busbar",
                "category": "Mechanicals",
                "supplier": "Ningbo Alloy Works",
                "country": "China",
                "qty": 1,
                "unit_cost": 118.00,
                "lead_time_days": 45,
                "single_source": True,
                "criticality": "High",
            },
            {
                "sub_assembly": "ASM-BUS-03",
                "component_id": "CMP-CAP-44",
                "description": "High-Temp DC-Link Film Capacitor",
                "category": "Passives",
                "supplier": "Dongguan CapTech",
                "country": "China",
                "qty": 6,
                "unit_cost": 9.25,
                "lead_time_days": 28,
                "single_source": False,
                "criticality": "Medium",
            },
            {
                "sub_assembly": "ASM-BUS-03",
                "component_id": "CMP-CON-19",
                "description": "IP68 High-Voltage Harness Header",
                "category": "Connectors",
                "supplier": "Monterrey Interconnect",
                "country": "Mexico",
                "qty": 3,
                "unit_cost": 16.00,
                "lead_time_days": 21,
                "single_source": False,
                "criticality": "Low",
            },
            {
                "sub_assembly": "ASM-COOL-04",
                "component_id": "CMP-CLD-01",
                "description": "Pin-Fin Liquid Cold Plate",
                "category": "Mechanicals",
                "supplier": "Detroit Thermal Systems",
                "country": "USA",
                "qty": 1,
                "unit_cost": 95.00,
                "lead_time_days": 30,
                "single_source": False,
                "criticality": "Medium",
            },
        ],
    },
    "SENS-HUB-300": {
        "name": "Autonomous Sensor Fusion Hub",
        "annual_volume": 40_000,
        "target_bom_cost": 225.00,
        "customers": [
            {"customer": "Pacific Fleet Motors", "region": "APAC", "annual_units": 22_000, "share_pct": 55},
            {"customer": "Nordic Drive AB", "region": "Europe", "annual_units": 18_000, "share_pct": 45},
        ],
        "bom": [
            {
                "sub_assembly": "ASM-COMP-01",
                "component_id": "CMP-SOC-88",
                "description": "Edge Vision Processing SoC",
                "category": "Semiconductors",
                "supplier": "SiliconCore Taiwan",
                "country": "Taiwan",
                "qty": 1,
                "unit_cost": 74.00,
                "lead_time_days": 90,
                "single_source": True,
                "criticality": "High",
            },
            {
                "sub_assembly": "ASM-COMP-01",
                "component_id": "CMP-PCB-08",
                "description": "8-Layer Rigid-Flex Main PCB",
                "category": "PCBs",
                "supplier": "Shenzhen Precision Circuits",
                "country": "China",
                "qty": 1,
                "unit_cost": 42.00,
                "lead_time_days": 35,
                "single_source": False,
                "criticality": "Medium",
            },
            {
                "sub_assembly": "ASM-IO-02",
                "component_id": "CMP-ETH-05",
                "description": "Automotive 1000BASE-T1 PHY",
                "category": "Semiconductors",
                "supplier": "RheinSemi GmbH",
                "country": "Germany",
                "qty": 4,
                "unit_cost": 6.50,
                "lead_time_days": 49,
                "single_source": False,
                "criticality": "Medium",
            },
            {
                "sub_assembly": "ASM-IO-02",
                "component_id": "CMP-CON-25",
                "description": "Quad-Port FAKRA Coax Connector",
                "category": "Connectors",
                "supplier": "Suzhou LinkTech",
                "country": "China",
                "qty": 2,
                "unit_cost": 11.50,
                "lead_time_days": 24,
                "single_source": False,
                "criticality": "Low",
            },
            {
                "sub_assembly": "ASM-ENC-03",
                "component_id": "CMP-ALU-11",
                "description": "CNC Machined Sensor Enclosure",
                "category": "Mechanicals",
                "supplier": "Ningbo Alloy Works",
                "country": "China",
                "qty": 1,
                "unit_cost": 34.00,
                "lead_time_days": 32,
                "single_source": False,
                "criticality": "Low",
            },
            {
                "sub_assembly": "ASM-ENC-03",
                "component_id": "CMP-SEAL-07",
                "description": "Fluorosilicone EMI Gasket Kit",
                "category": "Mechanicals",
                "supplier": "Midwest Polymer Corp",
                "country": "USA",
                "qty": 1,
                "unit_cost": 12.50,
                "lead_time_days": 14,
                "single_source": False,
                "criticality": "Low",
            },
        ],
    },
}

SAMPLE_PROMPTS = [
    "Explode BOM for EV-CTRL-500",
    "Which customers are affected by EV-CTRL-500?",
    "Where is CMP-IGBT-09 used?",
    "Who supplies CMP-CAP-44?",
    "Show BOM explosion for ASM-PWR-20",
]

PAGES = [
    "BOM Assistant",
    "Model Dashboard",
    "Supplier Dashboard",
    "Component Dashboard",
    "Cost Simulation",
]


# ---------------------------------------------------------------------------
# Entrypoint & navigation
# ---------------------------------------------------------------------------

def main() -> None:
    st.set_page_config(
        page_title="Databricks BOM Agent",
        page_icon="📋",
        layout="wide",
    )
    _init_state()

    with st.sidebar:
        st.title("Databricks BOM Agent")
        page = st.radio("Navigation", PAGES, label_visibility="collapsed")
        st.divider()

        if page == "BOM Assistant":
            st.radio(
                "Agent data source",
                ["Demo BOM data", "Live Databricks"],
                key="assistant_mode",
                help="Use local sample data for offline walkthroughs, or run the LangGraph workflow against Databricks.",
            )
            if st.button("Clear chat", width="stretch"):
                st.session_state.chat_messages = [_welcome_message()]
                st.rerun()
        else:
            model_ids = list(MODEL_CATALOG.keys())
            st.selectbox(
                "Selected model",
                model_ids,
                key="selected_model",
                format_func=lambda m: f"{m} — {MODEL_CATALOG[m]['name']}",
            )
            st.caption("Dashboards use representative sample BOM data.")

    if page == "BOM Assistant":
        render_chatbot()
    elif page == "Model Dashboard":
        render_model_dashboard()
    elif page == "Supplier Dashboard":
        render_supplier_dashboard()
    elif page == "Component Dashboard":
        render_component_dashboard()
    else:
        render_cost_simulation()


def _init_state() -> None:
    st.session_state.setdefault("chat_messages", [_welcome_message()])
    st.session_state.setdefault("assistant_mode", "Demo BOM data")
    st.session_state.setdefault("selected_model", "EV-CTRL-500")
    st.session_state.setdefault("sim_country_shocks", {"China": 30.0})
    st.session_state.setdefault("sim_category_shocks", {})


def _welcome_message() -> dict[str, Any]:
    return {
        "role": "assistant",
        "content": (
            "Ask a Bill of Materials question about a **model** (`EV-CTRL-500`, "
            "`PWR-INV-900`, `SENS-HUB-300`), **assembly** (`ASM-PWR-20`), or "
            "**component** (`CMP-IGBT-09`, `CMP-CAP-44`, `CMP-MCU-01`)."
        ),
        "rows": [],
        "meta": "",
    }


# ---------------------------------------------------------------------------
# Page 1: Chatbot BOM Assistant
# ---------------------------------------------------------------------------

def render_chatbot() -> None:
    st.header("BOM Assistant")
    st.caption(
        "Ask about BOM explosions, where-used model impact, customer impact, "
        "or supplier risk."
    )

    cols = st.columns(len(SAMPLE_PROMPTS))
    queued_prompt: str | None = None
    for idx, prompt in enumerate(SAMPLE_PROMPTS):
        if cols[idx].button(prompt, key=f"sample-{idx}", width="stretch"):
            queued_prompt = prompt

    for idx, msg in enumerate(st.session_state.chat_messages):
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg.get("meta"):
                st.caption(msg["meta"])
            rows = msg.get("rows") or []
            if rows:
                df = pd.DataFrame(rows)
                st.dataframe(df, width="stretch", hide_index=True)
                st.download_button(
                    "Download CSV",
                    data=df.to_csv(index=False).encode("utf-8"),
                    file_name=f"bom_result_{idx}.csv",
                    mime="text/csv",
                    key=f"dl-chat-{idx}",
                )

    typed_prompt = st.chat_input(
        "Ask a BOM question (e.g., Explode BOM for EV-CTRL-500)..."
    )
    user_prompt = queued_prompt or typed_prompt
    if not user_prompt:
        return

    st.session_state.chat_messages.append({"role": "user", "content": user_prompt})
    mode = st.session_state.assistant_mode
    if mode == "Demo BOM data":
        reply = _answer_from_demo(user_prompt)
    else:
        reply = _answer_from_live_workflow(user_prompt)

    st.session_state.chat_messages.append(reply)
    st.rerun()


def _answer_from_live_workflow(question: str) -> dict[str, Any]:
    try:
        from databricks_agent.agent.graph.workflow import workflow
    except Exception as exc:  # noqa: BLE001 — surface setup errors inside chat
        return {
            "role": "assistant",
            "content": (
                "Live Databricks workflow could not be initialized. "
                "Switch to **Demo BOM data** in the sidebar or check your `.env` "
                f"and LLM configuration.\n\n`{exc}`"
            ),
            "rows": [],
            "meta": "Live Databricks",
        }

    with _nonblocking_suggest_input():
        try:
            result = workflow.invoke(
                {
                    "question": question,
                    "query_results": [],
                    "sql_parameters": [],
                    "error": None,
                }
            )
        except Exception as exc:  # noqa: BLE001 — keep Streamlit page responsive
            return {
                "role": "assistant",
                "content": f"Workflow execution failed: `{exc}`",
                "rows": [],
                "meta": "Live Databricks",
            }

    answer = result.get("answer") or result.get("error") or "No response returned."
    rows = result.get("query_results") or []
    part = result.get("part_number") or "—"
    part_type = result.get("part_type") or "—"
    usecase = result.get("usecase") or "—"
    return {
        "role": "assistant",
        "content": answer,
        "rows": rows,
        "meta": f"Live Databricks | Part: {part} ({part_type}) | Analysis: {usecase}",
    }


@contextmanager
def _nonblocking_suggest_input():
    """Prevent suggest_part.read_reply() from blocking Streamlit on stdin."""
    from databricks_agent.agent.nodes import suggest_part

    original = suggest_part.read_reply

    def _no_stdin(_message: str) -> str:
        raise EOFError

    suggest_part.read_reply = _no_stdin
    try:
        yield
    finally:
        suggest_part.read_reply = original


def _answer_from_demo(question: str) -> dict[str, Any]:
    part_index = _demo_part_index()
    part_number = _extract_demo_part(question, list(part_index.keys()))

    if not part_number:
        candidate = _extract_candidate_token(question)
        suggestions = (
            get_close_matches(candidate.upper(), list(part_index.keys()), n=3, cutoff=0.45)
            if candidate
            else []
        )
        if suggestions:
            listed = ", ".join(f"`{s}` ({part_index[s]})" for s in suggestions)
            return {
                "role": "assistant",
                "content": (
                    f"Part `{candidate}` was not found in the catalog. "
                    f"Fuzzy Part-Number Resolution *(Prototype)* suggests: {listed}."
                ),
                "rows": [],
                "meta": "Demo mode | Fuzzy Part-Number Resolution (Prototype)",
            }
        return {
            "role": "assistant",
            "content": (
                "Include a valid part number in your question—for example "
                "`EV-CTRL-500`, `ASM-PWR-20`, or `CMP-IGBT-09`."
            ),
            "rows": [],
            "meta": "Demo mode",
        }

    part_type = part_index[part_number]
    allowed = USECASES_BY_PART_TYPE[part_type]
    usecase = _match_demo_usecase(question, part_type, allowed)
    if usecase is None:
        choices = ", ".join(f"`{u}`" for u in allowed)
        return {
            "role": "assistant",
            "content": (
                f"`{part_number}` is a **{part_type}**. I could not map your question "
                f"to an allowed analysis. Try asking about: {choices}."
            ),
            "rows": [],
            "meta": f"Demo mode | Part: {part_number} ({part_type})",
        }

    summary, rows = _run_demo_usecase(part_number, part_type, usecase)
    return {
        "role": "assistant",
        "content": summary,
        "rows": rows,
        "meta": f"Demo mode | Part: {part_number} ({part_type}) | Analysis: {usecase}",
    }


def _demo_part_index() -> dict[str, PartType]:
    index: dict[str, PartType] = {}
    for model_id, model_info in MODEL_CATALOG.items():
        index[model_id] = "model"
        for row in model_info["bom"]:
            index[row["sub_assembly"]] = "assembly"
            index[row["component_id"]] = "component"
    return index


def _extract_demo_part(question: str, known_parts: list[str]) -> str | None:
    for part in sorted(known_parts, key=len, reverse=True):
        matched = _span_in_question(question, part)
        if matched is not None:
            return part
    return None


def _extract_candidate_token(question: str) -> str | None:
    matches = re.findall(r"\b[A-Za-z]{2,}(?:-[A-Za-z0-9]+)+\b", question)
    return matches[0] if matches else None


def _match_demo_usecase(
    question: str,
    part_type: PartType,
    allowed: tuple[Usecase, ...],
) -> Usecase | None:
    q = question.lower()
    rules: list[tuple[Usecase, tuple[str, ...]]] = [
        ("customer_impact", ("customer", "client", "account", "buyer", "order")),
        ("supplier_impact", ("supplier", "vendor", "source", "lead time", "who supplies")),
        ("model_impact", ("where", "which model", "used in", "affected model", "model impact")),
        ("bom_explosion", ("explode", "bom", "inside", "children", "parts in", "breakdown")),
        ("component_impact", ("impact", "shortage", "risk", "component")),
    ]
    for candidate, keywords in rules:
        if candidate in allowed and any(kw in q for kw in keywords):
            return candidate
    if part_type == "model" and "bom_explosion" in allowed:
        return "bom_explosion"
    if part_type == "assembly" and "bom_explosion" in allowed:
        return "bom_explosion"
    if part_type == "component" and "model_impact" in allowed:
        return "model_impact"
    return allowed[0] if allowed else None


def _run_demo_usecase(
    part_number: str,
    part_type: PartType,
    usecase: Usecase,
) -> tuple[str, list[dict[str, Any]]]:
    if usecase == "bom_explosion":
        if part_type == "model":
            df = _model_bom_df(part_number)
            total = df["extended_cost"].sum()
            summary = (
                f"**{part_number}** (`{MODEL_CATALOG[part_number]['name']}`) contains "
                f"**{len(df)}** BOM lines across **{df['sub_assembly'].nunique()}** "
                f"sub-assemblies, totaling **${total:,.2f}** per unit."
            )
            return summary, df.to_dict("records")
        rows = _all_bom_df()
        sub = rows[rows["sub_assembly"] == part_number]
        summary = (
            f"Assembly **{part_number}** breaks down into **{len(sub)}** BOM entries "
            f"(across **{sub['model_id'].nunique()}** model(s))."
        )
        return summary, sub.to_dict("records")

    if usecase == "customer_impact":
        if part_type == "model":
            custs = MODEL_CATALOG[part_number]["customers"]
            total_units = sum(c["annual_units"] for c in custs)
            summary = (
                f"**{part_number}** ships to **{len(custs)}** customer(s) "
                f"representing **{total_units:,}** annual units."
            )
            return summary, custs
        all_rows = _all_bom_df()
        col = "sub_assembly" if part_type == "assembly" else "component_id"
        impacted_models = sorted(all_rows[all_rows[col] == part_number]["model_id"].unique())
        cust_rows = [
            {"model_id": mid, **cust}
            for mid in impacted_models
            for cust in MODEL_CATALOG[mid]["customers"]
        ]
        summary = (
            f"**{part_number}** feeds **{len(impacted_models)}** model(s) "
            f"({', '.join(impacted_models)}), impacting **{len(cust_rows)}** customer stream(s)."
        )
        return summary, cust_rows

    if usecase == "model_impact":
        all_rows = _all_bom_df()
        col = "sub_assembly" if part_type == "assembly" else "component_id"
        matched = all_rows[all_rows[col] == part_number]
        summary_df = (
            matched.groupby(["model_id", "model_name"], as_index=False)
            .agg(
                sub_assemblies=("sub_assembly", lambda s: ", ".join(sorted(set(s)))),
                qty_per_model=("qty", "sum"),
                extended_cost=("extended_cost", "sum"),
            )
        )
        summary = (
            f"**{part_number}** is used in **{len(summary_df)}** finished model(s): "
            f"{', '.join(summary_df['model_id'].tolist())}."
        )
        return summary, summary_df.to_dict("records")

    if usecase == "supplier_impact":
        all_rows = _all_bom_df()
        matched = all_rows[all_rows["component_id"] == part_number][
            [
                "component_id",
                "description",
                "supplier",
                "country",
                "lead_time_days",
                "single_source",
                "unit_cost",
                "model_id",
            ]
        ]
        sup = matched.iloc[0]
        risk_note = "single-sourced" if sup["single_source"] else "multi-sourced"
        summary = (
            f"**{part_number}** ({sup['description']}) is supplied by **{sup['supplier']}** "
            f"({sup['country']}), {sup['lead_time_days']}-day lead time, **{risk_note}**."
        )
        return summary, matched.to_dict("records")

    # component_impact
    all_rows = _all_bom_df()
    matched = all_rows[all_rows["component_id"] == part_number]
    total_annual = sum(
        row["extended_cost"] * MODEL_CATALOG[row["model_id"]]["annual_volume"]
        for _, row in matched.iterrows()
    )
    summary = (
        f"**{part_number}** impacts **{matched['model_id'].nunique()}** model(s) "
        f"with **${total_annual:,.0f}** in annual BOM spend."
    )
    return summary, matched.to_dict("records")


# ---------------------------------------------------------------------------
# Shared Dashboard Data Helpers
# ---------------------------------------------------------------------------

def _model_bom_df(model_id: str) -> pd.DataFrame:
    df = pd.DataFrame(MODEL_CATALOG[model_id]["bom"])
    df["extended_cost"] = (df["qty"] * df["unit_cost"]).round(2)
    return df


def _all_bom_df() -> pd.DataFrame:
    frames = []
    for model_id, info in MODEL_CATALOG.items():
        df = _model_bom_df(model_id)
        df.insert(0, "model_id", model_id)
        df.insert(1, "model_name", info["name"])
        frames.append(df)
    return pd.concat(frames, ignore_index=True)


def _render_download(df: pd.DataFrame, filename: str, key: str) -> None:
    st.download_button(
        "Download CSV",
        data=df.to_csv(index=False).encode("utf-8"),
        file_name=filename,
        mime="text/csv",
        key=key,
    )


# ---------------------------------------------------------------------------
# Page 2: Model Dashboard
# ---------------------------------------------------------------------------

def render_model_dashboard() -> None:
    model_id = st.session_state.selected_model
    info = MODEL_CATALOG[model_id]
    df = _model_bom_df(model_id)

    st.header(f"Model Impact Analysis — {model_id}")
    st.caption(f"{info['name']} | Annual Volume: {info['annual_volume']:,} units")

    total_cost = float(df["extended_cost"].sum())
    target_cost = float(info["target_bom_cost"])
    variance = total_cost - target_cost
    single_source_count = int(df["single_source"].sum())
    customers = info["customers"]

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Unit BOM Cost", f"${total_cost:,.2f}", delta=f"${variance:+.2f} vs target", delta_color="inverse")
    c2.metric("Unique Components", str(len(df)))
    c3.metric("Single-Source Parts", f"{single_source_count} / {len(df)}")
    c4.metric("Impacted Customers", str(len(customers)))

    left, right = st.columns(2)
    with left:
        st.subheader("BOM Cost by Category")
        by_cat = df.groupby("category", as_index=False)["extended_cost"].sum()
        st.bar_chart(by_cat, x="category", y="extended_cost")
    with right:
        st.subheader("BOM Cost by Sub-Assembly")
        by_sub = df.groupby("sub_assembly", as_index=False)["extended_cost"].sum()
        st.bar_chart(by_sub, x="sub_assembly", y="extended_cost")

    st.subheader("Customer Impact")
    cust_df = pd.DataFrame(customers)
    cust_df["annual_bom_exposure"] = (cust_df["annual_units"] * total_cost).round(0)
    st.dataframe(cust_df, width="stretch", hide_index=True)

    st.subheader("Model BOM Breakdown")
    st.dataframe(df, width="stretch", hide_index=True)
    _render_download(df, f"{model_id}_model_bom.csv", "dl-model")


# ---------------------------------------------------------------------------
# Page 3: Supplier Dashboard
# ---------------------------------------------------------------------------

def render_supplier_dashboard() -> None:
    model_id = st.session_state.selected_model
    info = MODEL_CATALOG[model_id]
    volume = info["annual_volume"]
    df = _model_bom_df(model_id)
    df["annual_spend"] = (df["extended_cost"] * volume).round(2)

    st.header(f"Supplier Impact — {model_id}")
    st.caption(f"Supplier exposure and regional concentration for {info['name']}")

    total_spend = float(df["extended_cost"].sum())
    single_spend = float(df.loc[df["single_source"], "extended_cost"].sum())
    single_pct = (single_spend / total_spend * 100) if total_spend else 0.0

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Active Suppliers", str(df["supplier"].nunique()))
    c2.metric("Sourcing Countries", str(df["country"].nunique()))
    c3.metric("Single-Source Share", f"{single_pct:.1f}%")
    c4.metric("Max Lead Time", f"{int(df['lead_time_days'].max())} days")

    left, right = st.columns(2)
    with left:
        st.subheader("BOM Cost per Unit by Supplier")
        by_sup = df.groupby("supplier", as_index=False)["extended_cost"].sum()
        st.bar_chart(by_sup, x="supplier", y="extended_cost")
    with right:
        st.subheader("BOM Cost per Unit by Country")
        by_country = df.groupby("country", as_index=False)["extended_cost"].sum()
        st.bar_chart(by_country, x="country", y="extended_cost")

    sup_summary = (
        df.groupby(["supplier", "country"], as_index=False)
        .agg(
            part_count=("component_id", "count"),
            single_source_parts=("single_source", "sum"),
            max_lead_time_days=("lead_time_days", "max"),
            unit_bom_spend=("extended_cost", "sum"),
            annual_spend=("annual_spend", "sum"),
        )
        .sort_values("unit_bom_spend", ascending=False)
    )
    st.subheader("Supplier Risk Summary")
    st.dataframe(sup_summary, width="stretch", hide_index=True)
    _render_download(sup_summary, f"{model_id}_suppliers.csv", "dl-supplier")


# ---------------------------------------------------------------------------
# Page 4: Component Dashboard
# ---------------------------------------------------------------------------

def render_component_dashboard() -> None:
    model_id = st.session_state.selected_model
    info = MODEL_CATALOG[model_id]
    df = _model_bom_df(model_id)

    st.header(f"Component Analysis — {model_id}")
    st.caption(f"Component cost drivers and lead-time profile for {info['name']}")

    f1, f2, f3 = st.columns(3)
    selected_cats = f1.multiselect(
        "Category",
        sorted(df["category"].unique()),
        default=sorted(df["category"].unique()),
    )
    selected_countries = f2.multiselect(
        "Country",
        sorted(df["country"].unique()),
        default=sorted(df["country"].unique()),
    )
    only_single = f3.checkbox("Single-source components only", value=False)

    filtered = df[
        df["category"].isin(selected_cats) & df["country"].isin(selected_countries)
    ]
    if only_single:
        filtered = filtered[filtered["single_source"]]

    if filtered.empty:
        st.info("No components match the selected filters.")
        return

    top_row = filtered.sort_values("extended_cost", ascending=False).iloc[0]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Components Shown", str(len(filtered)))
    c2.metric("Filtered Cost / Unit", f"${filtered['extended_cost'].sum():,.2f}")
    c3.metric("Avg Lead Time", f"{filtered['lead_time_days'].mean():.0f} days")
    c4.metric("Top Cost Driver", str(top_row["component_id"]), f"${top_row['extended_cost']:,.2f}")

    left, right = st.columns(2)
    with left:
        st.subheader("Extended Cost by Component")
        st.bar_chart(filtered, x="component_id", y="extended_cost")
    with right:
        st.subheader("Lead Time by Component (Days)")
        st.bar_chart(filtered, x="component_id", y="lead_time_days")

    st.subheader("Component Detail Table")
    st.dataframe(filtered, width="stretch", hide_index=True)
    _render_download(filtered, f"{model_id}_components.csv", "dl-component")


# ---------------------------------------------------------------------------
# Page 5: Cost Simulation (Categorized BOM Shock Simulator)
# ---------------------------------------------------------------------------

def render_cost_simulation() -> None:
    model_id = st.session_state.selected_model
    info = MODEL_CATALOG[model_id]
    df = _model_bom_df(model_id)

    st.header(f"BOM Cost Simulation — {model_id}")
    st.caption(
        "Model tariff or material cost shocks by sourcing country and component "
        "category (for example, a +30% cost increase on China-sourced parts)."
    )

    countries = sorted(df["country"].unique())
    categories = sorted(df["category"].unique())

    p1, p2, p3, p4 = st.columns(4)
    if p1.button("Preset: China +30%", width="stretch"):
        _apply_shock_preset(country_shocks={"China": 30.0}, category_shocks={})
    if p2.button("Preset: China +30% & Taiwan +15%", width="stretch"):
        _apply_shock_preset(country_shocks={"China": 30.0, "Taiwan": 15.0}, category_shocks={})
    if p3.button("Preset: Semiconductors +25%", width="stretch"):
        _apply_shock_preset(country_shocks={}, category_shocks={"Semiconductors": 25.0})
    if p4.button("Reset all to 0%", width="stretch"):
        _apply_shock_preset(country_shocks={}, category_shocks={})

    tab_country, tab_category, tab_volume = st.tabs(
        ["Country / Region Shocks (%)", "Category Shocks (%)", "Annual Volume"]
    )
    country_shocks: dict[str, float] = {}
    with tab_country:
        cols = st.columns(len(countries))
        for idx, country in enumerate(countries):
            key = f"shock_country_{country}"
            if key not in st.session_state:
                st.session_state[key] = float(
                    st.session_state.sim_country_shocks.get(country, 0.0)
                )
            country_shocks[country] = cols[idx].number_input(
                f"{country} (%)",
                min_value=-50.0,
                max_value=200.0,
                step=5.0,
                key=key,
            )

    category_shocks: dict[str, float] = {}
    with tab_category:
        cols = st.columns(len(categories))
        for idx, category in enumerate(categories):
            key = f"shock_category_{category}"
            if key not in st.session_state:
                st.session_state[key] = float(
                    st.session_state.sim_category_shocks.get(category, 0.0)
                )
            category_shocks[category] = cols[idx].number_input(
                f"{category} (%)",
                min_value=-50.0,
                max_value=200.0,
                step=5.0,
                key=key,
            )

    with tab_volume:
        annual_volume = st.number_input(
            "Annual production volume (units)",
            min_value=100,
            max_value=1_000_000,
            value=int(info["annual_volume"]),
            step=1_000,
            key=f"sim_volume_{model_id}",
        )

    st.caption(
        "Formula per component: Simulated Cost = Baseline Cost × "
        "(1 + Country Shock%) × (1 + Category Shock%)."
    )

    sim = _simulate_bom_costs(df, country_shocks, category_shocks)
    base_total = float(sim["extended_cost"].sum())
    sim_total = float(sim["simulated_cost"].sum())
    unit_delta = sim_total - base_total
    pct_delta = (unit_delta / base_total * 100) if base_total else 0.0
    annual_delta = unit_delta * annual_volume

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Baseline BOM Cost", f"${base_total:,.2f}")
    k2.metric("Simulated BOM Cost", f"${sim_total:,.2f}")
    k3.metric("Unit Cost Change", f"${unit_delta:+,.2f}", delta=f"{pct_delta:+.2f}%", delta_color="inverse")
    k4.metric("Annualized Impact", f"${annual_delta:+,.0f}")

    c_left, c_right = st.columns(2)
    with c_left:
        st.subheader("Cost Change by Country ($ / unit)")
        by_country = (
            sim.groupby("country", as_index=False)[["extended_cost", "simulated_cost", "cost_delta"]]
            .sum()
            .rename(columns={"extended_cost": "Baseline", "simulated_cost": "Simulated"})
        )
        st.bar_chart(by_country, x="country", y=["Baseline", "Simulated"])
    with c_right:
        st.subheader("Cost Change by Category ($ / unit)")
        by_cat = (
            sim.groupby("category", as_index=False)[["extended_cost", "simulated_cost", "cost_delta"]]
            .sum()
            .rename(columns={"extended_cost": "Baseline", "simulated_cost": "Simulated"})
        )
        st.bar_chart(by_cat, x="category", y=["Baseline", "Simulated"])

    st.subheader("Component-Level Cost Impact")
    display_cols = [
        "component_id",
        "description",
        "category",
        "supplier",
        "country",
        "qty",
        "unit_cost",
        "extended_cost",
        "effective_shock_pct",
        "simulated_cost",
        "cost_delta",
    ]
    ordered = sim[display_cols].sort_values("cost_delta", ascending=False)
    st.dataframe(ordered, width="stretch", hide_index=True)
    _render_download(ordered, f"{model_id}_cost_simulation.csv", "dl-sim")


def _apply_shock_preset(
    country_shocks: dict[str, float],
    category_shocks: dict[str, float],
) -> None:
    for key in list(st.session_state.keys()):
        if key.startswith("shock_country_"):
            country = key.removeprefix("shock_country_")
            st.session_state[key] = float(country_shocks.get(country, 0.0))
        elif key.startswith("shock_category_"):
            category = key.removeprefix("shock_category_")
            st.session_state[key] = float(category_shocks.get(category, 0.0))
    st.session_state.sim_country_shocks = dict(country_shocks)
    st.session_state.sim_category_shocks = dict(category_shocks)
    st.rerun()


def _simulate_bom_costs(
    df: pd.DataFrame,
    country_shocks: dict[str, float],
    category_shocks: dict[str, float],
) -> pd.DataFrame:
    sim = df.copy()
    country_mult = sim["country"].map(lambda c: 1.0 + country_shocks.get(c, 0.0) / 100.0)
    category_mult = sim["category"].map(lambda c: 1.0 + category_shocks.get(c, 0.0) / 100.0)
    combined_mult = country_mult * category_mult

    sim["effective_shock_pct"] = ((combined_mult - 1.0) * 100.0).round(2)
    sim["simulated_cost"] = (sim["extended_cost"] * combined_mult).round(2)
    sim["cost_delta"] = (sim["simulated_cost"] - sim["extended_cost"]).round(2)
    return sim


# ---------------------------------------------------------------------------
# Compatibility helper retained for programmatic callers
# ---------------------------------------------------------------------------

def run_question(part_number: str, part_type: PartType, usecase: Usecase) -> dict[str, Any]:
    """Run the fixed query for a part already confirmed in the UI."""
    from databricks_agent.agent.nodes.compose_answer import compose_answer
    from databricks_agent.agent.nodes.run_fixed_query import run_fixed_query

    state: dict[str, Any] = {
        "question": f"{USECASE_DESCRIPTIONS[usecase]} Part number: {part_number}.",
        "part_number": part_number,
        "part_type": part_type,
        "part_exists": True,
        "usecase": usecase,
        "query_results": [],
        "sql_parameters": [],
        "answer": "",
        "error": None,
    }
    state.update(run_fixed_query(state))
    state.update(compose_answer(state))
    return state


if __name__ == "__main__":
    main()

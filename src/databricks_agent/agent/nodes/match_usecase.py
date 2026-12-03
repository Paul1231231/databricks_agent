from typing import Literal

from pydantic import BaseModel, Field

from databricks_agent.agent.graph.state import (
    USECASES_BY_PART_TYPE,
    AgentState,
    Usecase,
)


class UsecaseDecision(BaseModel):
    usecase: Literal[
        "bom_explosion",
        "customer_impact",
        "model_impact",
        "component_impact",
        "supplier_impact",
        "unsupported",
    ] = Field(
        description="The single fixed analysis that answers the question, or unsupported."
    )


USECASE_DESCRIPTIONS: dict[Usecase, str] = {
    "bom_explosion": (
        "Break down the Bill of Materials for a model or assembly into its child "
        "sub-assemblies and components, including quantities and units of measure. "
        "Use for questions about what parts belong inside a product or assembly."
    ),
    "model_impact": (
        "Trace upward (where-used) to list which finished models or parent "
        "assemblies consume this component or assembly. "
        "Use for questions about where a part is used or which products are affected."
    ),
    "component_impact": (
        "Show the operational, inventory, or engineering impact of a purchased "
        "component across parent assemblies, open orders, or shortage exposure."
    ),
    "customer_impact": (
        "Identify customers, customer orders, or shipments affected by this "
        "model, assembly, or component."
    ),
    "supplier_impact": (
        "List approved suppliers, vendor lead times, or single-source risk "
        "for this purchased component."
    ),
}


from databricks_agent.config.settings import get_settings
from openai import OpenAI
import os

settings = get_settings()
client = OpenAI(
  api_key=settings.databricks_token,
  base_url=settings.databricks_llm_endpoint,
)

def match_usecase(state: AgentState) -> dict:
    part_type = state.get("part_type")
    part_number = state.get("part_number") or "this part"
    allowed = USECASES_BY_PART_TYPE.get(part_type, ())

    if not allowed:
        kind = part_type or "unknown part"
        return {
            "usecase": None,
            "error": (
                f"{part_number} is a {kind}. "
                "No fixed query is registered for that part type."
            ),
        }

    try:
        decision = _choose(state["question"], part_number, part_type, allowed)
    except Exception as exc:  # noqa: BLE001 — model failures become an answer
        return {
            "usecase": None,
            "error": f"Could not match the question to a query: {exc}",
        }

    if decision.usecase not in allowed:
        return {
            "usecase": None,
            "error": _unsupported_message(part_type, part_number, allowed),
        }

    return {
        "usecase": decision.usecase,
        "error": None,
    }


def _choose(question: str, part_number: str, part_type: str, allowed: tuple[Usecase, ...]):
    print('Identifying Use cases')
    listed = "\n".join(
        f"- {name}: {USECASE_DESCRIPTIONS[name]}" for name in allowed
    )
    prompt = f"""
You match one Bill of Materials question to exactly one fixed query.

The part {part_number} is a {part_type}.
The only allowed queries are:
{listed}

Choose unsupported when none of them answer the question.
Do not invent a query outside that list.
"""
    decision = client.chat.completions.parse(
        model="system.ai.gpt-oss-120b",
        timeout=60,
        messages=[
            {"role": "system", "content": prompt},
            {"role": "user", "content": question},
        ],
        response_format=UsecaseDecision
    )
    parsed = decision.choices[0].message.parsed
    print(parsed)
    if not isinstance(parsed, UsecaseDecision):
        raise TypeError("Use-case matching did not return the expected schema.")
    return parsed


def _unsupported_message(
    part_type: str,
    part_number: str,
    allowed: tuple[Usecase, ...],
) -> str:
    names = ", ".join(name.replace("_", " ") for name in allowed)
    return f"{part_number} is a {part_type}. Ask about: {names}."

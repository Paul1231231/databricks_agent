import re

from databricks_agent.agent.graph.state import AgentState, PartType
from databricks_agent.config.settings import get_settings
from databricks import sql


#***THIS IS JUST A PROTOTYPE. IT IS NOT TESTED***


# Change these three names to the item master in the warehouse.
ASSEMBLY_FACT_TABLE = "<paste you assembly table here>"
COMPONENT_FACT_TABLE = "<paste you component table here>"
MODEL_FACT_TABLE = "<paste you model table here>"




def check_part_exists(state: AgentState) -> dict:
    part_number = state.get("part_number")
    part_type = state.get("part_type")
    if not part_number:
        return {
            "part_exists": False,
            "error": "No part number to look up.",
        }
    if not part_type:
        return {
            "part_exists": False,
            "error": "No part type to look up.",
        }

    try:
        found = lookup_part(part_number, part_type)
    except Exception as exc:  # noqa: BLE001 — lookup failures become an answer
        return {
            "part_exists": False,
            "error": f"Part lookup failed: {exc}",
        }

    if found is None:
        return {
            "part_exists": False,
            "error": None,
        }

    if found:
        return {
            "part_exists": True,
            "error": None,
        }


def lookup_part(part_number: str, part_type: str) -> list[PartType] | None:
    """Return the distinct types for an exact part number, or None when it is absent.

    One item master is assumed: an id column and a type column. If assemblies,
    components, and models live in separate tables, this is the function to change.
    The guessed type from the model is not used here; the row decides.
    """
    if part_type == "assembly":
        table = ASSEMBLY_FACT_TABLE
    elif part_type == "component":
        table = COMPONENT_FACT_TABLE
    elif part_type == "model":
        table = MODEL_FACT_TABLE
    else:
        raise ValueError(f"Unknown part type: {part_type}")
    MATCH_SQL_QUERY = f"""
    SELECT COUNT(*) as count
    FROM {table}
    WHERE LOWER(name) = LOWER({part_number})
    """
    connection = sql.connect(
        server_hostname=get_settings().databricks_server_hostname,
        http_path=get_settings().databricks_http_path,
        access_token=get_settings().databricks_access_token,
    )
    cursor = connection.cursor()
    try:
        cursor.execute(MATCH_SQL_QUERY)
        rows = cursor.fetchall()
        count = rows[0]["count"] if rows else 0
    except Exception as e:
        raise ValueError(f"Failed to execute query: {e}")
    finally:
        cursor.close()
        connection.close()
    if not rows:
        return None

    if isinstance(count, int):
        if count == 0:
            raise ValueError(f"{part_number} not found")
        elif count > 0:
            return part_type
    else:
        raise ValueError(f"Unexpected count value: {count}")



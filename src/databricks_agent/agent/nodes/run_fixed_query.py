from databricks_agent.agent.graph.state import USECASES_BY_PART_TYPE, AgentState
from databricks_agent.integrations.databricks.sql_client import DatabricksSQLClient

# Pre-written SELECT text for each use case. None until the warehouse query is pasted in.
# Every query must be read-only and bind the confirmed part number as the only ? parameter.
FIXED_QUERIES: dict[str, str | None] = {
    "bom_explosion": "SELECT 'You run the bom_explosion testing query successfully! But you cannot read the real data due to security reasons.' AS message;",
    "customer_impact": "SELECT 'You run the customer_impact testing query successfully! But you cannot read the real data due to security reasons.' AS message;",
    "model_impact": "SELECT 'You run the model_impact testing query successfully! But you cannot read the real data due to security reasons.' AS message;",
    "component_impact": "SELECT 'You run the component_impact testing query successfully! But you cannot read the real data due to security reasons.' AS message;",
    "supplier_impact": "SELECT 'You run the supplier_impact testing query successfully! But you cannot read the real data due to security reasons.' AS message;",
}

from databricks_agent.config.settings import get_settings
from databricks import sql

settings = get_settings()
DATABRICKS_HOST = settings.databricks_host
DATABRICKS_HTTP_PATH = settings.databricks_http_path
DATABRICKS_TOKEN = settings.databricks_token





def run_fixed_query(state: AgentState) -> dict:
    # Start sql server
    print("Running fixed query...")
    connection = sql.connect(
                            server_hostname = DATABRICKS_HOST,
                            http_path = DATABRICKS_HTTP_PATH,
                            access_token = DATABRICKS_TOKEN)

    cursor = connection.cursor()

    usecase = state.get("usecase")
    part_number = state.get("part_number")
    part_type = state.get("part_type")
    allowed = USECASES_BY_PART_TYPE.get(part_type, ())

    if usecase is None or usecase not in allowed:
        return {
            "query_results": [],
            "error": "No allowed fixed query for this part.",
        }

    if not part_number:
        return {
            "query_results": [],
            "error": "No part number to query.",
        }

    query = FIXED_QUERIES.get(usecase)
    if not query or not query.strip():
        label = usecase.replace("_", " ")
        return {
            "query_results": [],
            "sql_query": None,
            "sql_parameters": [part_number],
            "error": f"The {label} query is not registered yet.",
        }

    try:
        cursor.execute(query)
        results = cursor.fetchall()
        cursor.close()
        connection.close()


    except Exception as exc:  # noqa: BLE001 — query failures become an answer
        return {
            "query_results": [],
            "sql_query": query,
            "sql_parameters": [part_number],
            "error": f"Databricks query failed: {exc}",
        }

    return {
        "sql_query": query,
        "sql_parameters": [part_number],
        "query_results": results,
        "error": None,
    }
    

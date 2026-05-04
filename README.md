# BigQuery Text-to-SQL MCP

This repo contains a lean MCP server that accepts a plain-English prompt and returns BigQuery Standard SQL. It was inspired by the schema-aware backend flow in `QueryWeaver/`, but ignores the frontend, auth, FalkorDB graph storage, and database execution UI.

## What It Provides

- MCP tool: `text_to_sql`
- Source schema: Google BigQuery metadata
- Output: generated SQL plus explanation, tables used, assumptions, warnings, and optional dry-run validation details
- LLM layer: LiteLLM, so you can use OpenAI, Anthropic, Gemini, Azure, Ollama, and other supported providers

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .
```

Configure Google credentials with one of the normal BigQuery auth methods:

```bash
export GOOGLE_APPLICATION_CREDENTIALS=/path/to/service-account.json
```

Set your LLM provider and optional defaults:

```bash
export OPENAI_API_KEY=...
export TEXT2SQL_MODEL=openai/gpt-4.1
export BIGQUERY_PROJECT_ID=my-gcp-project
export BIGQUERY_LOCATION=US
export BIGQUERY_DATASETS=analytics,warehouse
```

## Run

```bash
bigquery-text2sql-mcp
```

Equivalent:

```bash
python -m bigquery_text2sql_mcp.server
```

Example MCP client configuration:

```json
{
  "servers": {
    "bigquery-text2sql": {
      "command": "python",
      "args": ["-m", "bigquery_text2sql_mcp.server"],
      "env": {
        "GOOGLE_APPLICATION_CREDENTIALS": "/path/to/service-account.json",
        "OPENAI_API_KEY": "your-key",
        "TEXT2SQL_MODEL": "openai/gpt-4.1",
        "BIGQUERY_PROJECT_ID": "my-gcp-project",
        "BIGQUERY_DATASETS": "analytics,warehouse"
      }
    }
  }
}
```

## Tool Input

`text_to_sql` accepts:

- `prompt`: natural-language question or request
- `project_id`: optional BigQuery project override
- `location`: optional BigQuery location override, such as `US` or `asia-south1`
- `dataset_ids`: optional list of datasets, such as `["analytics", "warehouse"]`
- `table_ids`: optional exact tables, such as `["analytics.orders", "my-project.analytics.users"]`
- `max_tables`: optional schema cap
- `model`: optional LiteLLM model override
- `custom_instructions`: optional business rules or SQL preferences
- `validate`: optional BigQuery dry-run validation
- `allow_dml`: defaults to `false`; when false, only `SELECT` and `WITH` queries are allowed

## Example Result

```json
{
  "sql": "SELECT COUNT(*) AS order_count FROM `my-project.analytics.orders` WHERE order_date >= DATE_SUB(CURRENT_DATE(), INTERVAL 30 DAY)",
  "explanation": "Counts orders from the last 30 days.",
  "tables": ["my-project.analytics.orders"],
  "assumptions": [],
  "warnings": [],
  "validated": false,
  "bytes_processed": null
}
```

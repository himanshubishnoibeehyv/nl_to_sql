"""FastMCP entrypoint for BigQuery Text-to-SQL."""

from __future__ import annotations

from typing import Any

from dotenv import load_dotenv
from fastmcp import FastMCP

from .config import Settings
from .generator import generate_sql
from .schema import BigQuerySchemaProvider

load_dotenv()

mcp = FastMCP(
    name="bigquery-text2sql",
    instructions=(
        "Generate BigQuery Standard SQL from natural language using live "
        "BigQuery table metadata."
    ),
)


@mcp.tool(
    name="text_to_sql",
    description=(
        "Convert a natural-language prompt into BigQuery Standard SQL using "
        "BigQuery schema metadata. By default only SELECT/WITH SQL is allowed."
    ),
)
def text_to_sql(
    prompt: str,
    project_id: str | None = None,
    location: str | None = None,
    dataset_ids: list[str] | None = None,
    table_ids: list[str] | None = None,
    max_tables: int | None = None,
    model: str | None = None,
    custom_instructions: str | None = None,
    validate: bool = False,
    allow_dml: bool = False,
) -> dict[str, Any]:
    """MCP tool that returns SQL for a text prompt."""
    settings = Settings.from_env()
    resolved_project = project_id or settings.bigquery_project_id
    resolved_location = location or settings.bigquery_location
    resolved_datasets = dataset_ids or settings.bigquery_datasets or None
    resolved_max_tables = max_tables or settings.max_tables
    resolved_model = model or settings.text2sql_model

    provider = BigQuerySchemaProvider(project_id=resolved_project, location=resolved_location)
    tables = provider.load_schema(
        dataset_ids=resolved_datasets,
        table_ids=table_ids,
        max_tables=resolved_max_tables,
    )
    result = generate_sql(
        prompt=prompt,
        tables=tables,
        model=resolved_model,
        custom_instructions=custom_instructions,
        allow_dml=allow_dml,
    )

    bytes_processed = None
    if validate:
        bytes_processed = provider.dry_run(result.sql)
        result = result.__class__(
            sql=result.sql,
            explanation=result.explanation,
            tables=result.tables,
            assumptions=result.assumptions,
            warnings=result.warnings,
            validated=True,
            bytes_processed=bytes_processed,
        )

    payload = result.to_dict()
    payload["schema_tables_loaded"] = [table.full_name for table in tables]
    return payload


def main() -> None:
    """Run the MCP server over stdio."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()

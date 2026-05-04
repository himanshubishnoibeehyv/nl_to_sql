"""Tests for text-to-SQL prompt and response helpers."""

import pytest

from bigquery_text2sql_mcp.generator import (
    assert_allowed_sql,
    build_messages,
    parse_model_response,
)
from bigquery_text2sql_mcp.schema import ColumnSchema, TableSchema, format_schema_for_prompt


def _table() -> TableSchema:
    return TableSchema(
        project="proj",
        dataset="analytics",
        table="orders",
        description="Customer orders",
        columns=[
            ColumnSchema("order_id", "STRING", "REQUIRED", "Order identifier"),
            ColumnSchema("created_at", "TIMESTAMP", "NULLABLE", "Creation time"),
        ],
        partitioning="time:created_at",
        clustering=["order_id"],
    )


def test_schema_prompt_uses_quoted_fully_qualified_names():
    schema = format_schema_for_prompt([_table()])

    assert "`proj.analytics.orders`" in schema
    assert "created_at TIMESTAMP NULLABLE" in schema
    assert "partitioning=time:created_at" in schema


def test_build_messages_mentions_bigquery_and_json_contract():
    messages = build_messages("count orders", [_table()])

    assert "BigQuery Standard SQL" in messages[0]["content"]
    assert "Return exactly one JSON object" in messages[0]["content"]
    assert "count orders" in messages[1]["content"]


def test_parse_model_response_extracts_json_and_strips_sql_fence():
    result = parse_model_response(
        'Here is the query: {"sql": "```sql\\nSELECT COUNT(*) FROM `proj.analytics.orders`;\\n```", '
        '"explanation": "Counts orders", "tables": ["proj.analytics.orders"], '
        '"assumptions": [], "warnings": []}'
    )

    assert result.sql == "SELECT COUNT(*) FROM `proj.analytics.orders`"
    assert result.tables == ["proj.analytics.orders"]


def test_read_only_guard_rejects_mutating_sql():
    with pytest.raises(ValueError):
        assert_allowed_sql("DELETE FROM `proj.analytics.orders`", allow_dml=False)

    assert_allowed_sql("WITH recent AS (SELECT 1) SELECT * FROM recent", allow_dml=False)

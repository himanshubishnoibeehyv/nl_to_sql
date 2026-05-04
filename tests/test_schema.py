"""Tests for BigQuery schema helpers that do not require BigQuery credentials."""

import pytest

from bigquery_text2sql_mcp.schema import parse_dataset_id, parse_table_id


def test_parse_dataset_table_with_default_project():
    assert parse_table_id("analytics.orders", "proj") == ("proj", "analytics", "orders")


def test_parse_project_dataset_table():
    assert parse_table_id("other.analytics.orders", "proj") == (
        "other",
        "analytics",
        "orders",
    )


def test_parse_project_dataset():
    assert parse_dataset_id("other.analytics", "proj") == ("other", "analytics")


def test_parse_dataset_with_default_project():
    assert parse_dataset_id("analytics", "proj") == ("proj", "analytics")


def test_parse_table_id_rejects_invalid_shape():
    with pytest.raises(ValueError):
        parse_table_id("orders", "proj")

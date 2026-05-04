"""Configuration helpers for the BigQuery Text-to-SQL MCP server."""

from __future__ import annotations

import os
from dataclasses import dataclass


def _split_csv(value: str | None) -> list[str]:
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


@dataclass(frozen=True)
class Settings:
    """Runtime settings loaded from environment variables."""

    bigquery_project_id: str | None
    bigquery_location: str | None
    bigquery_datasets: list[str]
    text2sql_model: str
    max_tables: int

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            bigquery_project_id=os.getenv("BIGQUERY_PROJECT_ID"),
            bigquery_location=os.getenv("BIGQUERY_LOCATION"),
            bigquery_datasets=_split_csv(os.getenv("BIGQUERY_DATASETS")),
            text2sql_model=os.getenv("TEXT2SQL_MODEL", "openai/gpt-4.1"),
            max_tables=int(os.getenv("TEXT2SQL_MAX_TABLES", "80")),
        )

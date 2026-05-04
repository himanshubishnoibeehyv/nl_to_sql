"""LLM-backed BigQuery SQL generation."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from .schema import TableSchema, format_schema_for_prompt


READ_ONLY_STARTERS = ("SELECT", "WITH")


@dataclass(frozen=True)
class SQLGenerationResult:
    """Structured result returned by the MCP tool."""

    sql: str
    explanation: str = ""
    tables: list[str] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    validated: bool = False
    bytes_processed: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "sql": self.sql,
            "explanation": self.explanation,
            "tables": self.tables,
            "assumptions": self.assumptions,
            "warnings": self.warnings,
            "validated": self.validated,
            "bytes_processed": self.bytes_processed,
        }


def build_messages(
    prompt: str,
    tables: list[TableSchema],
    custom_instructions: str | None = None,
    allow_dml: bool = False,
) -> list[dict[str, str]]:
    """Build the chat messages sent to the text-to-SQL model."""
    schema_text = format_schema_for_prompt(tables)
    allowed_sql = (
        "SELECT-only analytical SQL"
        if not allow_dml
        else "valid BigQuery Standard SQL"
    )
    extra = f"\nAdditional user instructions:\n{custom_instructions.strip()}" if custom_instructions else ""
    return [
        {
            "role": "system",
            "content": (
                "You are an expert BigQuery Standard SQL generator. "
                f"Generate {allowed_sql} from natural language and the supplied schema. "
                "Use fully qualified table names wrapped in backticks. "
                "Do not invent tables or columns. Prefer explicit column lists over SELECT *. "
                "For date math, use BigQuery functions such as CURRENT_DATE(), DATE_SUB(), "
                "TIMESTAMP_SUB(), EXTRACT(), and DATE_TRUNC() as appropriate. "
                "Return exactly one JSON object with keys: sql, explanation, tables, "
                "assumptions, warnings. The sql value must contain only SQL, no markdown."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Natural language prompt:\n{prompt.strip()}\n\n"
                f"BigQuery schema:\n{schema_text or 'No schema was discovered.'}"
                f"{extra}"
            ),
        },
    ]


def parse_model_response(response: str) -> SQLGenerationResult:
    """Parse a model response into a SQLGenerationResult."""
    data = _parse_json_object(response)
    sql = _clean_sql(str(data.get("sql", "")))
    if not sql:
        raise ValueError("Model response did not include SQL.")
    return SQLGenerationResult(
        sql=sql,
        explanation=str(data.get("explanation", "") or ""),
        tables=_as_string_list(data.get("tables")),
        assumptions=_as_string_list(data.get("assumptions")),
        warnings=_as_string_list(data.get("warnings")),
    )


def assert_allowed_sql(sql: str, allow_dml: bool = False) -> None:
    """Reject mutating SQL unless the caller explicitly allows it."""
    if allow_dml:
        return
    starter = re.sub(r"^\s*\([^)]*\)\s*", "", sql).lstrip().split(None, 1)
    first = starter[0].upper() if starter else ""
    if first not in READ_ONLY_STARTERS:
        raise ValueError(
            "Generated SQL is not read-only. Set allow_dml=true to permit non-SELECT SQL."
        )


def generate_sql(
    prompt: str,
    tables: list[TableSchema],
    model: str,
    custom_instructions: str | None = None,
    allow_dml: bool = False,
) -> SQLGenerationResult:
    """Generate BigQuery SQL using LiteLLM."""
    if not prompt or not prompt.strip():
        raise ValueError("prompt is required")
    if not tables:
        raise ValueError("No BigQuery tables were found for SQL generation.")

    try:
        from litellm import completion
    except ImportError as exc:  # pragma: no cover - depends on optional install
        raise RuntimeError("litellm is required. Install with `pip install -e .`.") from exc

    messages = build_messages(prompt, tables, custom_instructions, allow_dml)
    completion_args = {
        "model": model,
        "messages": messages,
        "temperature": 0,
        "top_p": 1,
    }
    try:
        response = completion(
            **completion_args,
            response_format={"type": "json_object"},
        )
    except Exception as exc:  # pragma: no cover - provider-specific behavior
        if "response_format" not in str(exc).lower():
            raise
        response = completion(**completion_args)
    content = response.choices[0].message.content
    result = parse_model_response(content)
    assert_allowed_sql(result.sql, allow_dml)
    return result


def _parse_json_object(response: str) -> dict[str, Any]:
    try:
        return json.loads(response)
    except json.JSONDecodeError:
        pass

    candidates = []
    depth = 0
    start = None
    for index, char in enumerate(response):
        if char == "{":
            if depth == 0:
                start = index
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0 and start is not None:
                candidates.append(response[start:index + 1])
                start = None

    for candidate in reversed(candidates):
        try:
            parsed = json.loads(candidate)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            continue
    raise ValueError("Model response was not valid JSON.")


def _clean_sql(sql: str) -> str:
    sql = sql.strip()
    fence = re.fullmatch(r"```(?:sql)?\s*(.*?)\s*```", sql, flags=re.IGNORECASE | re.DOTALL)
    if fence:
        sql = fence.group(1).strip()
    return sql.rstrip(";").strip()


def _as_string_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item) for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []

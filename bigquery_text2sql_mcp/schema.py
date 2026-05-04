"""BigQuery schema discovery and formatting."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable


@dataclass(frozen=True)
class ColumnSchema:
    """Metadata for one BigQuery column."""

    name: str
    data_type: str
    mode: str = "NULLABLE"
    description: str = ""


@dataclass(frozen=True)
class TableSchema:
    """Metadata for one BigQuery table."""

    project: str
    dataset: str
    table: str
    description: str = ""
    columns: list[ColumnSchema] = field(default_factory=list)
    partitioning: str | None = None
    clustering: list[str] = field(default_factory=list)

    @property
    def full_name(self) -> str:
        return f"{self.project}.{self.dataset}.{self.table}"

    @property
    def quoted_name(self) -> str:
        escaped = self.full_name.replace("`", "\\`")
        return f"`{escaped}`"


def parse_table_id(table_id: str, default_project: str | None) -> tuple[str | None, str, str]:
    """Parse dataset.table or project.dataset.table."""
    parts = [part.strip(" `") for part in table_id.split(".") if part.strip(" `")]
    if len(parts) == 2:
        return default_project, parts[0], parts[1]
    if len(parts) == 3:
        return parts[0], parts[1], parts[2]
    raise ValueError(
        f"Invalid table id {table_id!r}. Use dataset.table or project.dataset.table."
    )


def parse_dataset_id(dataset_id: str, default_project: str | None) -> tuple[str | None, str]:
    """Parse dataset or project.dataset."""
    parts = [part.strip(" `") for part in dataset_id.split(".") if part.strip(" `")]
    if len(parts) == 1:
        return default_project, parts[0]
    if len(parts) == 2:
        return parts[0], parts[1]
    raise ValueError(f"Invalid dataset id {dataset_id!r}. Use dataset or project.dataset.")


def _format_field_type(field: Any) -> str:
    field_type = getattr(field, "field_type", "UNKNOWN")
    fields = getattr(field, "fields", None) or []
    if not fields:
        return field_type
    nested = ", ".join(f"{child.name} {_format_field_type(child)}" for child in fields)
    return f"{field_type}<{nested}>"


def _flatten_fields(fields: Iterable[Any], prefix: str = "") -> list[ColumnSchema]:
    columns: list[ColumnSchema] = []
    for field_obj in fields:
        name = f"{prefix}.{field_obj.name}" if prefix else field_obj.name
        columns.append(
            ColumnSchema(
                name=name,
                data_type=_format_field_type(field_obj),
                mode=getattr(field_obj, "mode", "NULLABLE"),
                description=getattr(field_obj, "description", "") or "",
            )
        )
        nested_fields = getattr(field_obj, "fields", None) or []
        if nested_fields:
            columns.extend(_flatten_fields(nested_fields, name))
    return columns


class BigQuerySchemaProvider:
    """Loads table metadata from BigQuery."""

    def __init__(self, project_id: str | None = None, location: str | None = None):
        try:
            from google.cloud import bigquery
        except ImportError as exc:  # pragma: no cover - depends on optional install
            raise RuntimeError(
                "google-cloud-bigquery is required. Install with `pip install -e .`."
            ) from exc

        self._bigquery = bigquery
        self.client = bigquery.Client(project=project_id, location=location)

    def load_schema(
        self,
        dataset_ids: list[str] | None = None,
        table_ids: list[str] | None = None,
        max_tables: int = 80,
    ) -> list[TableSchema]:
        """Load schema for exact tables, selected datasets, or the whole project."""
        if max_tables <= 0:
            raise ValueError("max_tables must be greater than zero")

        table_refs = self._resolve_table_refs(dataset_ids, table_ids, max_tables)
        schemas: list[TableSchema] = []
        for table_ref in table_refs[:max_tables]:
            table = self.client.get_table(table_ref)
            time_partitioning = getattr(table, "time_partitioning", None)
            range_partitioning = getattr(table, "range_partitioning", None)
            partitioning = None
            if time_partitioning:
                partitioning = f"time:{time_partitioning.field or '_PARTITIONTIME'}"
            elif range_partitioning:
                partitioning = f"range:{range_partitioning.field}"

            schemas.append(
                TableSchema(
                    project=table.project,
                    dataset=table.dataset_id,
                    table=table.table_id,
                    description=table.description or "",
                    columns=_flatten_fields(table.schema),
                    partitioning=partitioning,
                    clustering=list(table.clustering_fields or []),
                )
            )
        return schemas

    def dry_run(self, sql: str) -> int:
        """Validate SQL with a BigQuery dry run and return estimated bytes processed."""
        job_config = self._bigquery.QueryJobConfig(dry_run=True, use_query_cache=False)
        query_job = self.client.query(sql, job_config=job_config)
        return int(query_job.total_bytes_processed or 0)

    def _resolve_table_refs(
        self,
        dataset_ids: list[str] | None,
        table_ids: list[str] | None,
        max_tables: int,
    ) -> list[Any]:
        if table_ids:
            refs = []
            for table_id in table_ids:
                project, dataset, table = parse_table_id(table_id, self.client.project)
                if not project:
                    raise ValueError(
                        "project_id is required when table_ids use dataset.table format"
                    )
                refs.append(self._bigquery.TableReference.from_string(
                    f"{project}.{dataset}.{table}"
                ))
            return refs

        datasets = dataset_ids or [dataset.dataset_id for dataset in self.client.list_datasets()]
        refs = []
        for dataset_id in datasets:
            project, dataset = parse_dataset_id(dataset_id, self.client.project)
            if not project:
                raise ValueError("project_id is required when dataset_ids omit a project")
            dataset_ref = self._bigquery.DatasetReference(project, dataset)
            for table_item in self.client.list_tables(dataset_ref):
                refs.append(table_item.reference)
                if len(refs) >= max_tables:
                    return refs
        return refs


def format_schema_for_prompt(tables: list[TableSchema]) -> str:
    """Render BigQuery metadata into compact text for the LLM prompt."""
    sections: list[str] = []
    for table in tables:
        header = f"Table: {table.quoted_name}"
        if table.description:
            header += f" - {table.description}"
        attrs = []
        if table.partitioning:
            attrs.append(f"partitioning={table.partitioning}")
        if table.clustering:
            attrs.append(f"clustering={', '.join(table.clustering)}")
        if attrs:
            header += f" ({'; '.join(attrs)})"

        column_lines = []
        for column in table.columns:
            line = f"  - {column.name} {column.data_type} {column.mode}"
            if column.description:
                line += f": {column.description}"
            column_lines.append(line)
        sections.append("\n".join([header, *column_lines]))
    return "\n\n".join(sections)

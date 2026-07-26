from __future__ import annotations

from typing import Literal

import sqlalchemy as sa
from alembic import op


ConstraintType = Literal["check", "foreignkey", "primary", "unique"]


def table_exists(
    table_name: str,
    *,
    schema: str | None = None,
    inspector: sa.Inspector | None = None,
) -> bool:
    inspector = inspector or sa.inspect(op.get_bind())
    return inspector.has_table(table_name, schema=schema)


def column_exists(
    table_name: str,
    column_name: str,
    *,
    schema: str | None = None,
    inspector: sa.Inspector | None = None,
) -> bool:
    inspector = inspector or sa.inspect(op.get_bind())
    return any(
        column["name"] == column_name
        for column in inspector.get_columns(table_name, schema=schema)
    )


def index_exists(
    table_name: str,
    index_name: str,
    *,
    schema: str | None = None,
    inspector: sa.Inspector | None = None,
) -> bool:
    inspector = inspector or sa.inspect(op.get_bind())
    return any(
        index["name"] == index_name
        for index in inspector.get_indexes(table_name, schema=schema)
    )


def constraint_exists(
    table_name: str,
    constraint_name: str,
    constraint_type: ConstraintType,
    *,
    schema: str | None = None,
    inspector: sa.Inspector | None = None,
) -> bool:
    inspector = inspector or sa.inspect(op.get_bind())
    if constraint_type == "check":
        constraints = inspector.get_check_constraints(table_name, schema=schema)
    elif constraint_type == "foreignkey":
        constraints = inspector.get_foreign_keys(table_name, schema=schema)
    elif constraint_type == "unique":
        constraints = inspector.get_unique_constraints(table_name, schema=schema)
    else:
        primary_key = inspector.get_pk_constraint(table_name, schema=schema)
        return primary_key.get("name") == constraint_name
    return any(constraint.get("name") == constraint_name for constraint in constraints)


def foreign_key_exists(
    table_name: str,
    constraint_name: str,
    *,
    schema: str | None = None,
    inspector: sa.Inspector | None = None,
) -> bool:
    return constraint_exists(
        table_name,
        constraint_name,
        "foreignkey",
        schema=schema,
        inspector=inspector,
    )


def make_column_non_nullable_safe(
    table_name: str,
    column_name: str,
    *,
    schema: str | None = None,
) -> None:
    """Set PostgreSQL NOT NULL while minimizing ACCESS EXCLUSIVE lock time."""

    connection = op.get_bind()
    if connection.dialect.name != "postgresql":
        raise RuntimeError("safe NOT NULL conversion is PostgreSQL-only")

    inspector = sa.inspect(connection)
    columns = inspector.get_columns(table_name, schema=schema)
    column = next((item for item in columns if item["name"] == column_name), None)
    if column is None:
        raise ValueError(f"column {table_name}.{column_name} does not exist")
    if not column["nullable"]:
        return

    preparer = connection.dialect.identifier_preparer
    quoted_table = preparer.quote(table_name)
    qualified_table = (
        f"{preparer.quote_schema(schema)}.{quoted_table}" if schema else quoted_table
    )
    quoted_column = preparer.quote(column_name)
    constraint_name = f"ck_{table_name}_{column_name}_not_null"
    quoted_constraint = preparer.quote(constraint_name)

    null_count = connection.execute(
        sa.text(
            f"SELECT count(*) FROM {qualified_table} "
            f"WHERE {quoted_column} IS NULL"
        )
    ).scalar_one()
    if null_count:
        raise ValueError(
            f"column {table_name}.{column_name} contains {null_count} NULL values"
        )

    if not constraint_exists(
        table_name,
        constraint_name,
        "check",
        schema=schema,
    ):
        connection.execute(
            sa.text(
                f"ALTER TABLE {qualified_table} ADD CONSTRAINT {quoted_constraint} "
                f"CHECK ({quoted_column} IS NOT NULL) NOT VALID"
            )
        )
    connection.execute(
        sa.text(
            f"ALTER TABLE {qualified_table} VALIDATE CONSTRAINT {quoted_constraint}"
        )
    )
    op.alter_column(table_name, column_name, nullable=False, schema=schema)
    connection.execute(
        sa.text(
            f"ALTER TABLE {qualified_table} DROP CONSTRAINT {quoted_constraint}"
        )
    )

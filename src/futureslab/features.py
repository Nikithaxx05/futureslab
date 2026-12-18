"""Cardinality-preserving joins of releases to research decisions."""

from pathlib import Path

import duckdb
import polars as pl


def join_latest(decisions: pl.DataFrame, path: Path, series: list[str], mode: str) -> pl.DataFrame:
    """Add one nullable column per requested series. Retain every input decision."""
    predicates = {
        "market": "o.available_at <= d.decision",
        "system": (
            "o.ingested_at <= d.decision AND "
            "(o.available_at IS NULL OR o.available_at <= d.decision)"
        ),
    }
    predicate = predicates[mode]
    if len(set(series)) != len(series) or set(series) & set(decisions.columns):
        raise ValueError("Feature column names must be distinct")
    frame = decisions.with_row_index("_decision_id")
    with duckdb.connect() as db:
        db.register("decision_rows", frame.to_arrow())
        for name in series:
            rows = db.execute(
                f"""
                SELECT d._decision_id, v.value
                FROM decision_rows AS d
                LEFT JOIN LATERAL (
                    SELECT o.value FROM read_parquet($1, hive_partitioning=false) AS o
                    WHERE o.series = $2 AND o.event_at <= d.decision AND {predicate}
                    ORDER BY o.event_at DESC, coalesce(o.available_at, o.ingested_at) DESC,
                             o.ingested_at DESC, o.vintage DESC
                    LIMIT 1
                ) AS v ON true
                ORDER BY d._decision_id
                """,
                [str(path), name],
            ).fetchall()
            frame = frame.with_columns(pl.Series(name, [row[1] for row in rows], dtype=pl.Float64))
    return frame.drop("_decision_id")

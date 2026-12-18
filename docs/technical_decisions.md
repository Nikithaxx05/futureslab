# Technical decisions

- Use local Parquet snapshots and DuckDB to keep segments inspectable and avoid a service dependency.
- Use Polars for schema-preserving Parquet operations. Retain the Python state machine for stateful roll selection and transaction accounting where readability matters.
- Use explicit source dates for delivery constraints. A generic last-Friday rule would give incorrect dates for some instruments.
- Fail on missing roll overlap and incompatible data. A forward-fill would substitute a different price observation without an auditable execution assumption.
- Apply point-in-time eligibility before ranking revisions. Keeping one latest-only observation per event would erase the earlier vintage.

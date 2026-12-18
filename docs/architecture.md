# Architecture

The CLI feeds source bytes into a SHA-256-addressed bronze store. A manifest records the first retrieval of each identical payload. Silver Parquet partitions hold normalized rows. Quality JSON and whole-file quarantine preserve evidence when a futures import fails. Each Parquet file is replaced atomically. Multi-file gold publication has no transaction boundary.

DuckDB reads observation vintages directly from Parquet. Polars handles schema conversion and tabular persistence. Python dataclasses hold contract reference and quote state for explicit stateful roll and accounting logic. NumPy calculates descriptive metrics, xarray represents station temperature elements, and Matplotlib generates continuity charts.

# Testing strategy

Financial tests use hand-checked P&L and controlled roll gaps. Property tests vary negative and positive settlements and reconcile gross P&L, costs and net P&L. Temporal tests cover late publication, later vintages and appended events. Integration tests exercise immutable snapshots, idempotent imports, rejected input, DuckDB and Parquet, a mocked NOAA response and the end-to-end demo.

Run `make check`. Coverage reflects the executed local environment. GitHub Actions checks Python 3.11 and 3.13 after repository publication.

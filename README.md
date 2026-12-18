# FuturesLab

FuturesLab is a local, point-in-time commodity futures engineering demonstration. It preserves source snapshots, constructs curves from individual-expiry quotes, and tests whether daily futures P&L can be reproduced without using data which arrived after the decision. Futures examples use deterministic synthetic contracts. A NOAA station ingestion run verifies the external weather workflow.

```mermaid
flowchart LR
    A[Licensed quotes, NOAA, EIA] --> B[Bronze snapshots and hashes]
    B --> C[Silver Parquet and quality findings]
    C --> D[As-of selection and contract eligibility]
    D --> E[Gold curves, adjusted prices and signals]
    D --> F[Next-settlement ledger and P&L]
```

## Quick start

```bash
uv sync --locked --extra dev
uv run futureslab demo
uv run futureslab report
make check
make benchmark
```

Generated data and figures are under `data/`. Inspect the [research report](reports/research.md), [benchmark measurements](reports/benchmarks.json), and [technical audit](reports/audit.md) for scope and measured results.

## Real-data paths

```bash
uv run futureslab ingest --source weather
uv run futureslab ingest --source fundamentals
uv run futureslab ingest --source futures --file /path/to/licensed-quotes.parquet
uv run futureslab validate
uv run futureslab --config configs/demo.toml build-continuous
uv run futureslab build-curves
uv run futureslab build-features
uv run futureslab backtest --strategy carry --market NYMEX:CL
```

Export `EIA_API_KEY` before using the fundamentals adapter. See the [data dictionary](docs/data_dictionary.md) for quote fields and [data feasibility notes](docs/data_feasibility.md) for source limitations. The [as-of SQL example](sql/as_of.sql) runs against the offline demonstration.

The simulator assumes fills at the next observed settlement, models explicit per-contract costs and reports independent market sleeves. Review [limitations](docs/limitations.md) before interpreting the outputs.

## Local evidence

The offline demo processed 2,434 synthetic futures quotes across 30 simulated contracts. The live NOAA archive was downloaded and imported into 172,916 derived feature rows. The final-vintage leakage experiment changed two of three historical feature values. The recorded local runs passed 19 tests on both Python 3.11 and 3.13 and measured 86% branch-enabled package coverage, including 91% for continuous construction and 86% for backtesting. [Coverage artifact](reports/coverage.json)

On the 29,504-quote synthetic workload, median ingest took 2.02 seconds and median contract-level backtesting took 82.5 milliseconds. [Benchmark details](reports/benchmarks.json)

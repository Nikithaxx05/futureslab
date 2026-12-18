# FuturesLab

Energy futures research can mistake a change in the quoted contract for a trading return, or use an inventory revision that arrived after a decision. FuturesLab keeps the original data and timestamps, builds curves from dated contracts, and reconciles position-level cash flows separately from continuous prices.

```mermaid
flowchart LR
    A[EIA, NOAA and licensed exchange data] --> B[Checksummed source snapshots]
    B --> C[Validated Parquet and vintages]
    C --> D[As-of selection and contract eligibility]
    D --> E[Curves and continuous prices]
    D --> F[Next-settlement ledger and P&L]
```

## Verified evidence

| Input | Research use |
|---|---|
| Published April 2020 NYMEX WTI event | In a retrospective May-to-June stitch, a naive $2.16/bbl gain included a $58.06/bbl switch gap. A long May contract held across the interval lost $55,900 gross. |
| EIA energy fundamentals | Ingested public crude inventories, production and Lower 48 gas storage. Source versions are preserved. Dated original WPSR vintages support daily availability comparisons. |
| NOAA CPC | Imported 10,980 regional observations across three degree-day products in 2020. Historical files lack verified dissemination timestamps. |
| Synthetic panels | Exercise roll construction, next-settlement execution, late liquidity, revision selection and interrupted publication. |

[Phase 2 findings, methods, coverage and benchmark evidence](reports/phase2.md)

[WTI event](reports/figures/phase2-wti-event.png) · [Regional heating demand proxy](reports/figures/phase2-regional-hdd.png) · [Synthetic roll construction](reports/figures/synthetic_futures-SIM-SIM0-calendar-market-buffer5-continuity.png)

## Reproduce

```bash
uv sync --locked --extra dev
make check
uv run futureslab demo
uv run python -m futureslab.energy_case
uv run python -m futureslab.energy_sources --data-dir data/phase2/public --weather-year 2020
uv run python benchmarks/phase2.py
```

The engineering demo runs offline. The public ingestion needs network access. The licensed Databento workflow starts with a cost estimate and requires a reviewed contract/session crosswalk. Restricted source files stay under ignored local data directories. [Data setup and acquisition](docs/phase2-acquisition.md)

The April event gives a narrow empirical accounting check. A broader timestamped CL/NG settlement-and-liquidity panel, executable fills, and a production-grade contract master remain open. Strategy metrics from the offline demo reflect synthetic inputs.

[Contributor guide and exercises](docs/contributing.md) · [Technical interview guide](docs/phase2-interview.md) · [Phase 1 baseline](reports/research.md)

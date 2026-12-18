# Contributor guide

## Read these ten files first

| File | Responsibility |
|---|---|
| `cli.py` | Baseline commands and error reporting |
| `storage.py` | Bronze digests, atomic Parquet publication and as-of queries |
| `ingestion.py` | Canonical vendor imports and normalization |
| `energy_sources.py` | EIA and CPC source formats, retry and provenance |
| `databento_adapter.py` | Explicit mapping of raw statistics to normalized quote vintages |
| `energy_calendar.py` | Product termination rules and supplied settlement calendar |
| `quality.py` | Financial integrity and anomaly checks |
| `continuous.py` | Decision information sets, curves and contract selection |
| `features.py` | Cardinality-preserving release joins |
| `backtesting.py` | Position changes, mark-to-market and ledger costs |

Follow raw bytes into the bronze hash directory, then find the silver Parquet partition with the same digest. The session engine filters quote vintages before contract selection. Decisions and fills enter the ledger at distinct times. Gold exploratory price curves and executed holdings have separate outputs.

## Verify a roll manually

On April 20, 2020, the reported May WTI settlement was −$37.63 and June was $20.43, derived from the reported closing spread. A May-to-June stitch adds $58.06 per barrel to the price change. Subtract that from the naive cross-contract change of +$2.16 to get the same-contract May change of −$55.90. One long CL contract has a multiplier of 1,000 barrels, giving −$55,900 gross variation margin before fees. These are arithmetic checks using retrospective reports. A comparable ledger requires timestamped fill assumptions.

Generally, a daily contract's gross contribution is `quantity_previous × multiplier × (mark_today − mark_previous)`. Fees are `abs(quantity_change) × (commission + tick × multiplier × (half_spread_ticks + slippage_ticks))`. The backward additive series accumulates later `new − old` overlaps into earlier prices. The ratio series multiplies earlier prices by later `new / old` overlaps when both inputs are positive. Annualized positive-price curve carry is `365 × log(front / deferred) / maturity_gap_days`.

## Extend and diagnose

For a new product, document currency, tick, multiplier, business calendar, last trading and notice rules, and fixture cases for a holiday and an early settlement. Preserve source identifiers and date-version the reference when economics change. For a new data source, archive bytes before normalization, preserve explicit event and observed availability times, and make historical availability nullable where evidence is missing.

Run `uv run pytest tests/test_phase2.py -q`. To trigger the leak in a local exercise, replace the decision filter with an event-only filter in the feature join. The early publication and future-append assertions should fail. Restore the filter and rerun. For a failed ingest, inspect monitoring JSON, locate the raw hash, verify the checksum, and read the matching quality and quarantine records. Retry against the same fixture or payload and verify the row count and previous partition digest.

## Five practical exercises

1. Add a CL calendar fixture where the 25th is a holiday and prove the prior-business-day adjustment by hand.
2. Extend the delayed-open-interest test with a revision arriving exactly at the following cutoff. Explain the inclusion boundary.
3. Add a two-market shared-capital ledger without weakening per-market cash reconciliation.
4. Implement a producer for one verified archived EIA release with a sourced release-time bound and a vintage integrity test.
5. Add a moving-block bootstrap on an independently sourced daily P&L series. Explain why the April event cannot support that inference.

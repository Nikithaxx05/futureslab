# Research report

FuturesLab demonstrates expiry-aware, point-in-time futures engineering. The demonstration uses 2,434 synthetic quotes spanning 30 contracts and two markets. The real NOAA pipeline processed 172,916 derived station weather rows. No licensed individual-expiry prices were available for empirical validation. [NOAA run manifest](noaa-manifest.json)

## Data lineage and quality

Source bytes are hashed and recorded in bronze. Silver normalizes fields and quarantines whole futures payloads with integrity failures. Gold results use as-of contract rows and explicit selection rules. The demo injects a negative volume. The quality report flags the record and withholds its data partition. [Architecture](../docs/architecture.md) · [Temporal rules](../docs/point_in_time.md)

## Synthetic futures results

The demo compares raw, additive and multiplicative price histories. Calendar and liquidity selection are compared across zero, base and doubled base costs. Carry and momentum decisions are frozen before chronological evaluation. In the final test slice, calendar/base carry net P&L was −762.99 for SIM0 and +143.19 for SIM1. Calendar/base momentum was +790.64 and +983.58 respectively. Strategy output reflects the deterministic price generator, assumed fills and rolling state inherited from prior periods.

## Leakage experiment

| Decision | Flawed final-vintage join | Point-in-time join |
|---|---:|---:|
| Before initial publication | −8 | Missing |
| After initial publication | −8 | +10 |
| At revision | −8 | −8 |

Using the final value changed two features, supplying an early observation and reversing the sign of a known value. [Synthetic metrics](demo-summary.json)

## Local benchmarks

Median timings over five measured repetitions after one warm-up, rounded in milliseconds. One DuckDB as-of microbenchmark uses the same two-vintage panel in both cases. [Raw timing samples](benchmarks.json)

| Synthetic quotes | Import | Dedup read | Session cutoff | Continuous | Curves | Backtest | DuckDB aggregate |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1,200 | 84.1 | 15.2 | 1.1 | 1.1 | 2.7 | 3.9 | 0.5 |
| 29,504 | 2,022.1 | 319.9 | 28.2 | 24.1 | 40.9 | 82.5 | 1.0 |

Memory was unmeasured. Other local verification ran concurrently during part of the benchmark.

## Highest-value next work

1. License individual-expiry settlements, listing calendars and reference snapshots, then audit coverage and release timestamps.
2. Collect original EIA releases and archived forecast issue times so fundamentals or weather can be tested using authentic historical information sets.
3. Validate next-session execution and costs, then run a preregistered walk-forward evaluation with dependence-aware confidence intervals.

See the [technical audit](audit.md) and [limitations](../docs/limitations.md) for all remaining research boundaries.

## Generated figures and walk-forward test

[Continuous series and roll dates](figures/synthetic_futures-SIM-SIM0-calendar-market-buffer5-continuity.png) · [Selected curves](figures/synthetic_futures-SIM-SIM0-calendar-market-buffer5-curves.png) · [Momentum P&L and drawdown](figures/synthetic_futures-SIM-SIM0-calendar-market-buffer5-momentum.png)

The supplementary momentum walk-forward experiment selects from three predefined lookbacks using only the preceding history. Each fold begins with a flat portfolio and warm indicators. Fold metrics and selected parameters are recorded in the machine-readable summary. [Methodology](../docs/research_methodology.md) · [Synthetic metrics](demo-summary.json)

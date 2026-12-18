# Phase 2 validation and engineering audit

## Published WTI event

The CFTC reports that May 2020 WTI settled at $18.27 on April 17, −$37.63 on April 20 and $10.01 on expiry April 21. Subtracting the reported May-minus-June closing spreads gives approximate June settlements of $25.03 and $20.43 on April 17 and April 20. The June reconstruction uses the rounded published spreads. [CFTC staff report, pages 11–14](https://www.cftc.gov/media/5296/InterimStaffReportNYMEX_WTICrudeOil/download)

| April 17 to April 20 diagnostic | Observed or calculated |
|---|---:|
| Unadjusted May-to-June stitch | +$2.16/bbl, or +11.82% |
| April 20 June-minus-May price level gap | +$58.06/bbl |
| May repricing before a hypothetical settlement roll | −$55.90/bbl |
| Long one May contract over the interval | −$55,900 gross |
| Long one June contract over the interval | −$4,600 gross |
| Backward additive April 17 level | $76.33/bbl |
| Ratio adjustment across the switch | Undefined |

These are arithmetic scenarios with no claim about fills or fee observations. The case does not estimate an investable strategy, liquidity-rule turnover, or statistical significance. The licensed driver compares three buffer sizes, calendar and previous-session liquidity rules, adjustment methods, net costs and turnover once a sufficiently complete panel is supplied. [WTI chart](figures/phase2-wti-event.png) · [Machine-readable evidence](phase2-evidence.json)

## Public-source integration

| Source | Rows | Observation coverage |
|---|---:|---|
| EIA commercial crude stocks | 2,307 | 1982-08-20 to 2026-12-11 |
| EIA field production | 2,290 | 1983-01-07 to 2026-12-11 |
| EIA Lower 48 gas storage | 885 | 2010-01-01 to 2026-12-11 |
| Original WPSR archive tables | 6 vintage rows | Releases April 15, 22 and 29, 2020 |
| Current WNGSR machine-readable release | 3 report entries | December 17, 2026 issue |
| NOAA CPC census divisions and CONUS | 10,980 | Calendar year 2020 |

The phase 1 GHCN snapshot contained 466,034 raw records. It produced 57,614 HDD18, 57,614 CDD18 and 57,688 precipitation rows, with zero duplicate series/date keys. Heating and cooling features often share the same source temperature inputs. They are distinct features rather than independent weather observations. The CPC products cover nine Census divisions and CONUS, using utility-gas household or population weights supplied by NOAA. These are proxies for weather-driven demand. [Regional HDD chart](figures/phase2-regional-hdd.png) · [Data acquisition and manifest semantics](../docs/phase2-acquisition.md)

The EIA archive confirmed 518.640 million barrels for the week ending April 17 and 527.631 million barrels for the week ending April 24. A date-only gate withheld each observation on its release date and admitted it the following date. The latest history agrees with the archived values for both weeks. No revisions were observed in that narrow comparison. Most public history and weather rows are eligible only in system mode after the actual retrieval. [Source hashes and comparison](phase2-evidence.json)

## Controlled leakage and operation

- Observation-date plus final-vintage joins differed at 24 of 36 synthetic decisions. Twelve were prepublication effects and twelve came from using a revision in the initial-vintage window.
- Seven of 65 synthetic liquidity decisions changed when a late statistic was moved to the settlement clock. Appending it with the original late timestamp changed zero same-session selections.
- A same-settlement execution assumption credited $42.62 before the permitted next-settlement path accrued any mark-to-market. This measures timing on a synthetic fixture.
- Interrupting a Parquet write after partial bytes were written left the existing partition byte-for-byte intact. The test then retried and checked the new value. The store verifies bronze checksums before reusing a digest and quarantines unreadable Parquet input. Atomicity is per partition, and a complete catalog transaction remains open.

## Performance

MacBookAir10,1, Apple M1, 8 GiB. Three measured repetitions following a warm-up, one fresh process per scale, DuckDB configured with two threads. Times are medians, measured on synthetic data. Peak RSS includes the process and setup, not an incremental allocation estimate.

| Rows | Parquet write | Polars latest revision | DuckDB as-of batch | Peak RSS |
|---:|---:|---:|---:|---:|
| 10,000 | 0.79 ms | 1.01 ms | 2.68 ms | 222 MiB |
| 100,000 | 3.54 ms | 4.79 ms | 8.88 ms | 275 MiB |
| 1,000,000 | 13.28 ms | 35.09 ms | 68.27 ms | 585 MiB |

The separate expiry-aware backtest fixture ran in 32.80 ms median on the 12,292-quote, four-market synthetic workload. Methods, counts, package versions and individual repetitions are recorded in [the benchmark JSON](phase2-benchmarks.json).

## Verification and open items

The Phase 1 baseline independently reproduced 19 tests, 86% combined branch-enabled package coverage, 2,434 synthetic futures rows and the original leakage mechanism. Its [remote CI](https://github.com/Nikithaxx05/futureslab/actions/runs/50388922980) passed on both Python versions. Phase 2 passed 37 tests. Combined branch-enabled package coverage was 79%. Branch-only coverage was 38/40 (95%) for backtesting, 40/42 (95%) for continuous selection, 4/4 (100%) for feature joins and 7/8 (88%) for storage. [Phase 2 coverage artifact](phase2-coverage.json)

- Databento credentials were absent. Cost estimates, vendor-statistics normalization on real files, complete CL/NG history, and archived liquidity remain unverified. No charges were incurred.
- Trading calendars and notices require a verified source. The supplied-calendar engine handles exact sessions and settlement times, while the repository omits an all-period authoritative calendar.
- NOAA forecast issuance and dissemination need validation before forecast features may be backtested. This work runs genuine archive ingestion for observed degree days. It does not process a live GRIB/NetCDF forecast.
- Data quality checks and startup/validation commands provide local monitoring evidence. There is no standing job or alerting service.
- Licensed research requires timestamp/contract reconciliation and empirical diagnostics before carry, momentum, or block-bootstrap uncertainty can be interpreted.

[Contributor guide](../docs/contributing.md) · [Interview guide](../docs/phase2-interview.md)

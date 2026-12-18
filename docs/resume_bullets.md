# Resume bullets

Use these as evidence-backed descriptions of the project when you can explain and reproduce the work. The futures inputs are synthetic.

## Quantitative engineering

- Built a DuckDB and Parquet research pipeline with SHA-256 snapshot lineage and point-in-time revision selection, verified on 2,434 synthetic futures quotes across 30 simulated contracts.
- Verified a NOAA GHCN-Daily import with 172,916 derived station weather rows and enforced retrieval-time availability for the revision-unsafe archive.

## Quantitative research

- Compared raw, additive and ratio-adjusted synthetic futures series with a contract-level carry and momentum simulator that books roll trades and explicit costs.
- Demonstrated revision leakage in a controlled inventory experiment, where use of the final vintage changed two of three historical feature values.

## Engineering and research

- Built and tested expiry-aware roll selection and next-settlement P&L for two synthetic markets, with transaction ledgers and gross-to-net reconciliation.
- Verified a real NOAA weather ingestion path and implemented separate market and system availability modes to preserve historical research cutoffs.

## Phase 2 options

### Quantitative engineering

- Implemented checksum-verified EIA and NOAA ingestion covering 5,482 weekly EIA history rows and 10,980 regional weather rows, retaining archive vintages and testing availability separately from retrieval. [Evidence](../reports/phase2-evidence.json)
- Hardened a contract-level futures research pipeline with delayed-liquidity selection and interrupted-publication recovery. Measured a 68.27 ms median DuckDB as-of batch on one million synthetic input rows. [Benchmarks](../reports/phase2-benchmarks.json)

### Quantitative research

- Reconciled the April 2020 NYMEX WTI event and isolated a $58.06/bbl contract-switch gap from a $55,900 gross loss on one long May contract over the analyzed interval. [Case study](../reports/phase2.md)
- Validated point-in-time controls against original EIA releases and controlled synthetic data, where final-vintage joins changed 24 of 36 historical feature values and misdated liquidity changed seven selections. [Evidence](../reports/phase2-evidence.json)

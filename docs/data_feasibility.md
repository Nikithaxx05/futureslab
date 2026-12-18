# Data feasibility

- Individual expiry futures require licensed files with authoritative metadata and availability timestamps. No redistributable historical expiry panel was verified. Continuous tickers cannot supply this history. Import local CSV or Parquet and check your provider's redistribution terms.
- [EIA API](https://www.eia.gov/opendata/documentation.php) requires a personal key. EIA documents a variable lag between its [release and API update](https://www.eia.gov/opendata/faqs.php). The current history can be collected in snapshot vintages. Historical release vintages cannot be inferred from that history.
- [NOAA GHCN-Daily](https://www.ncei.noaa.gov/pub/data/ghcn/daily/readme.txt) provides station observations and quality flags. Its station archive is a changing snapshot. The adapter uses retrieval time for system availability and leaves market availability empty.

The NOAA URL returned a 1,822,264-byte gzip file. The adapter extracted 172,916 quality-filtered derived feature rows spanning 1869-01-01 through 2026-12-11. The source may revise those values. The [run manifest](../reports/noaa-manifest.json) records the exact payload digest, retrieval time and station. Raw provider data is excluded from Git.

-- Run after futureslab demo using DuckDB from the repository directory.
SELECT series, event_at, value, unit, vintage
FROM read_parquet('data/silver/synthetic_fundamentals/partition=*/data.parquet')
WHERE event_at <= TIMESTAMPTZ '2023-01-03 18:10:00+00'
  AND available_at <= TIMESTAMPTZ '2023-01-03 18:10:00+00'
QUALIFY row_number() OVER (
  PARTITION BY series, event_at
  ORDER BY available_at DESC, ingested_at DESC, vintage DESC
) = 1;

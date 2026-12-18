# Data dictionary

## Licensed futures file

CSV or Parquet uses one row per exchange, root, delivery contract, session and source availability vintage.

| Fields | Meaning |
|---|---|
| exchange, root, year, month | Product and delivery identifiers |
| symbol | Optional canonical root, month code and four-digit year |
| last_trade, expiry, first_notice | Provider-supplied ISO dates, with first notice nullable |
| multiplier, tick, currency | Positive contract size and minimum price increment, plus currency |
| session, settlement, volume | Exchange-local session, quoted settlement and traded contracts |
| open, high, low, close, open_interest | Optional daily OHLC and outstanding contracts |
| event_at, available_at, ingested_at | Offset-aware ISO timestamps for marking, source release and system observation |
| revision | Optional provider revision label |

Missing ingestion time defaults to file retrieval. Import original vintage rows separately with distinct availability times. Supply consistent reference metadata across the panel. Availability applies to every field in a quote. If open interest was published later than settlement, give it its own revised row or omit it.

## Other datasets

Weather and fundamentals use series, event_at, value, unit, available_at, ingested_at and vintage. The logical observation key is series plus event time. The raw content hash identifies the snapshot. NOAA also retains the local observation date. Gold table grain is one row per market/session for continuous and P&L, and per market/session/contract for curves and transaction lines. Partition names encode dataset, market, rule and research mode where applicable.

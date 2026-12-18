# Interview preparation

## 90-second explanation

FuturesLab addresses a common research failure: combining continuous prices and revised observations as if both were directly tradable and known on the decision date. The project keeps original source snapshots and stores release and retrieval timestamps. It builds expiry-level curves, compares three continuous price representations, and computes variation margin from the quantity and multiplier of the contract actually held. The deliberate inventory leakage experiment shows how using a final revision changes past decisions. The project includes a real NOAA ingestion workflow and a reproducible synthetic futures workflow. Licensed contract history and authentic archived release vintages are needed before drawing empirical trading conclusions.

## Five-minute walkthrough

1. Show the data dictionary and a bronze manifest. Explain hash-based idempotency, quarantine and per-file atomic publication.
2. Run the as-of SQL. Move the decision across the initial and revised releases and explain why ranking occurs after time filtering.
3. Display a curve and a roll. The two legs have different quoted levels. Show additive and ratio adjustments and why appending a future roll changes prior adjusted levels.
4. Open the ledger. Trace mark-to-market, close and open orders, per-contract fees and net cash flow through one roll.
5. Present the synthetic leakage outputs, test coverage and real NOAA manifest. Explain what data would be required for a live empirical study.

## Technical questions

| Question | Answer |
|---|---|
| Why continuous contracts? | Individual contracts terminate. A consistent selection rule yields comparable history across expiries. |
| How can adjustment introduce bias? | Future roll adjustments change reconstructed historical levels. A level-based signal could see those future gaps. |
| How is P&L calculated? | Previous holdings multiply settlement changes for the same contract. Trades incur separate commission, spread and slippage costs. |
| What is the shape convention? | Deferred minus front gives a positive spread in contango. Annualized carry uses the reverse price ratio. |
| How do expiry and first notice matter? | The earlier of first notice and last trade constrains eligibility, with an additional buffer. |
| How do delayed releases and revisions work? | Filter by the appropriate source and system timestamp first, then select the latest eligible vintage. |
| Why DuckDB and Parquet? | Local analytical SQL, compressed columnar reads and portable artifacts without server operations. |
| Why Polars? | Typed column transformations and Parquet I/O fit normalization. No speed claim is made against pandas. |
| How are negative prices handled? | Integrity rules accept finite negative settlements. Positive-only ratios and logarithms are undefined outside their domain. |
| How does ingestion remain idempotent? | Identical source bytes have one SHA-256 identity. Overlapping quote files deduplicate on read and conflicting records raise an error. |
| How is data quality verified? | The schema, duplicated keys, dates, prices and activity are checked before publication. Warnings preserve suspicious but plausible values. |
| What prevents look-ahead? | Release cutoffs, frozen decisions, original execution marks, and next-settlement fills. Tests cover late volume and final revised values. |
| Which assumptions matter most? | Availability, settlement fill realism, delivery constraints, costs and completeness of the listed contract population. |
| What would production need? | Licensed data, versioned reference calendars, a transactional catalog, revision accounting and independently monitored ingest jobs. |
| Which component required the most care? | Roll accounting, because selection, execution, marking and delivery cutoffs use distinct clocks. |
| Where is the evidence? | The research report links the synthetic outputs, measured benchmarks, test coverage and NOAA manifest. |

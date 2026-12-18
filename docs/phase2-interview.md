# Interview preparation

## 90 seconds

FuturesLab asks how energy futures research changes when you preserve the individual contracts and the time when information became available. I would start with the April 2020 WTI example. A chart that switches from May to June appears to rise while an investor still holding May loses money. The project makes that difference inspectable using an exchange contract multiplier and a ledger that marks the old contract before executing the roll. Separately, the point-in-time code filters on the research decision before choosing a vintage. The energy data pipeline downloads real EIA inventory, production and gas-storage data, and NOAA degree days weighted by utility-gas customers or population. Those files carry provenance and availability constraints. The April event validates a mechanism, and the synthetic fixtures deliberately break it. Broader claims about roll schedules and strategy performance need a licensed individual-expiry settlement and liquidity panel.

## Five-minute walkthrough

1. **0:00–0:45.** Show the April WTI chart, then compute the May variation margin and May-to-June gap using the source report.
2. **0:45–1:45.** Follow a public EIA payload from its SHA-256 manifest to a Parquet observation. Show how an archive date and ingestion time differ.
3. **1:45–2:45.** Walk through the prior-session liquidity cutoff and the synthetic experiment where moving release timestamps changes selections.
4. **2:45–4:00.** Explain first notice, last trade, the explicit exchange calendar, settlement time and the next-settlement ledger. Read one signed trade and fee line.
5. **4:00–5:00.** Show the interruption regression, coverage and million-row benchmark. Explain the missing vendor crosswalk and how it can be verified before an empirical backtest.

## Twenty implementation questions

| Question | Answer |
|---|---|
| Why keep separate source and system timestamps? | A vendor might have captured a quote before our backfill retrieved it. Market and system modes need different information sets. |
| How are EIA release dates used? | Archived reports support a strict prior-calendar-day comparison. Exact intraday release timestamps stay unset in those vintage rows. |
| Why does a WNGSR midnight timestamp stay out of research? | The source formats a date label at midnight. It gives no evidence that the file could be accessed at that time. |
| What does `ts_ref` identify? | It is a provider reference field. The adapter requires an explicit mapping to a quote’s contract and session. |
| What if “definition” includes a spread? | The reference crosswalk admits reviewed NYMEX CL and NG outrights. Unmapped statistics are excluded. |
| Why use `ts_recv` for availability? | It marks vendor capture. For research it is an observable time that comes after source dissemination and may lag direct exchange access. |
| How is an OI update added? | An eligible timestamped revision carries the published statistic while retaining the settlement already observed. The lagged roll reads the prior settlement session. |
| What if a record is appended tomorrow? | Eligibility filters today’s inputs using today’s decision time. Added late records change only subsequent decisions that can see them. |
| How do expiration rules differ? | CL is three exchange business days before the prior-month 25th, with adjustment when that date is closed. NG is three exchange business days before delivery month begins. |
| How do you handle shortened sessions? | The supplied settlement calendar includes the actual cutoff. Quotes and missing dates are checked against it. |
| How is delivery risk prevented? | Eligibility uses the earlier notice or last-trade date and a buffer. The licensed study also exits if the next scheduled settlement would cross the hard cutoff. |
| What if May settles negative? | Dollar P&L stays defined and arithmetic gaps remain meaningful. Positive-price ratio adjustment and log carry are unavailable. |
| How does the roll affect cash? | Mark the old quantity with the old contract change. Then book signed close/open trades and subtract both legs’ costs. |
| Why can back-adjusted history change? | The algorithm moves historical levels by future overlap gaps. Those revised levels are analytical output and are absent from signal inputs. |
| How do you handle missing marks? | A missing held mark stops the simulation. An unobservable roll overlap stops analytical construction. |
| Why can one market use a different calendar? | Product-specific trading restrictions and special cutoffs can differ. The licensed driver requires one supplied schedule valid for the markets in the job. |
| What survives an interrupted write? | The existing partition remains visible because the replacement occurs only once the temporary Parquet file has been written. |
| What does the one-million-row benchmark establish? | It measures local vectorized Parquet and as-of query workloads with synthetic rows. The event-driven ledger is measured separately on an expiry fixture. |
| Does the April event validate a strategy? | It identifies a cross-contract accounting error and a domain failure for relative returns. One event cannot establish predictive value. |
| What would make a larger study credible? | Verified instrument and publication mapping, explicit missingness and licensing, predeclared roll rules, realistic cost scenarios, and dependence-aware uncertainty on a sufficiently large holdout. |

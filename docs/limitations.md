# Limitations

- No licensed individual-expiry history was verified. Empirical carry, momentum, execution and market-impact conclusions are unavailable.
- NOAA is single-station observed weather. HDD and CDD use the midpoint of daily extrema and an 18 °C base. Precipitation uses reported daily totals. There is no regional weighting, archived forecast product or release vintage.
- EIA live API execution requires a key. The adapter handles daily-format periods and a single response. Releases with revised histories require archived publications for historical research.
- Session calendars and delivery dates rely on source files. Calendar roll buffers use calendar days. Missing held-contract marks stop the backtest. Holiday gap checks are heuristic.
- Marks use the first represented settlement vintage. Subsequent official corrections are visible to eligible decisions, and the simulator does not post correction cash flows.
- Market sleeves do not share margin or capital. Costs are hypothetical, and settlement fills, integer fixed sizing, zero financing and open final positions are explicit assumptions.
- The demo provides fixed chronological slices and sensitivity runs. The momentum walk-forward includes isolated folds. Dependent confidence intervals and production research inference are deferred.
- Bronze and silver publication is a single-writer local workflow. There is no catalog transaction, authoritative source-ID registry or production alert delivery.

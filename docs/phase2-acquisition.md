# Energy data acquisition and provenance

## Databento and CME

Create a [Databento account](https://databento.com/) and generate a key from the account API Keys page. Set `DATABENTO_API_KEY` in your local shell. Avoid pasting the value into chat, terminal history, or a committed file. One way to enter it on macOS without echo is `read -rs DATABENTO_API_KEY; export DATABENTO_API_KEY` in zsh.

```bash
uv run python scripts/databento_energy.py --start 2020-04-01 --end 2020-05-01
uv run python scripts/databento_energy.py --start 2016-01-01 --end 2026-12-01
```

These issue metadata quote requests for four dataset/symbol/schema combinations, print the account-specific USD estimates, then exit. `GLBX.MDP3` parent symbols `CL.FUT` and `NG.FUT` request individual contracts along with possible spreads. `definition` supplies instrument identity and contract reference data. `statistics` supplies settlements, cleared volume and open interest. End dates are exclusive UTC. Start with April 2020 to validate coverage. Compare the longer quote before choosing additional history. Databento documents feed coverage from June 2010 and inconsistent settlement flags before November 2015. The longer quote starts in January 2016 for that reason. No key was available for an actual quote or download. [Dataset](https://databento.com/docs/datasets/glbx-mdp3) · [Cost API](https://databento.com/docs/api-historical) · [Historical flag issue](https://issues.databento.com/roadmap/glbxmdp3-inconsistent-normalization-of-settlement-price-stat-flags-prior-to-2015-11-20)

After explicit approval, repeat the selected request with `--download --approved-usd AMOUNT`. The amount is the maximum accepted estimate. Databento bills actual bytes, so confirm vendor account limits separately if the budget must be hard. The default does not authorize charges. Restrict raw outputs to `data/private/`. CME DataMine offers historical settlements under a separate license. No free, redistributable CL/NG settlement-and-liquidity panel was verified. [CME settlement access](https://www.cmegroup.com/articles/faqs/access-to-cme-group-settlement-data-faq.html)

## Normalize licensed files

1. Build the instrument/session crosswalk from the reviewed definitions, outright futures listings and dated CME calendar. Match the exact `publisher_id,instrument_id,ts_ref` strings in the statistics CSV to a unique canonical outright and session. The remaining fields follow [the quote dictionary](data_dictionary.md), excluding fields supplied by statistics. This step requires real vendor data and manual verification.
2. Select the settlement flags permitted under the vendor's normalization rules for that date range. Inspect exceptions and reject deleted statistics unless their semantics have been encoded and tested.
3. Run the normalization and licensed study.

```bash
uv run python -m futureslab.databento_adapter \
  --statistics data/private/energy-statistics.csv \
  --crosswalk data/private/energy-session-crosswalk.csv \
  --settlement-flags REVIEWED_FLAG
uv run python -m futureslab.energy_case --calendar data/private/cme-sessions.csv \
  > data/private/energy-study.json
```

The calendar CSV requires `session,settlement_at` with ISO dates and offset-aware, product-appropriate cutoffs. Include surrounding reference dates for all listed delivery months, even untraded months present in the panel. Separate CL and NG studies if settlement cutoffs or business-day calendars differ. Review first notice and last trade from exchange or vendor reference. The adapter keeps actual capture and ingestion times distinct and carries late volume or open interest forward as separate revisions.

## EIA and NOAA

```bash
uv run python -m futureslab.energy_sources --data-dir data/phase2/public --weather-year 2020
uv run python -m futureslab.energy_case
```

The EIA paths use public weekly crude inventories, crude production, Lower 48 gas storage, and the current original WNGSR machine-readable release. The moving histories are retrieval vintages. WNGSR release-date metadata was preserved. Its midnight field is a date label, so it remains ineligible for market-mode joins without a verified timestamp. For API v2 access, [register with EIA](https://www.eia.gov/opendata/register.php), set `EIA_API_KEY`, then use `futureslab ingest --source fundamentals --series PET.WCESTUS1.W --unit "Thousand Barrels"`. The public paths above need no key. Original WPSR issues are [dated by EIA](https://www.eia.gov/petroleum/supply/weekly/archive/). Holiday schedules and the release of individual formats require separate review.

NOAA CPC publishes census-division and CONUS degree days using population weights and, for heating, utility gas household weights. The ingestion reads degree-days in °F based on NOAA's 65 °F threshold. The original GHCN single-station provider remains available. CPC histories are observation snapshots and lack historical dissemination records. NOAA's [GFS archive](https://www.ncei.noaa.gov/products/weather-climate-models/global-forecast) documents cycle time and lead time. Cycle initialization alone does not establish when a forecast file reached a user. Forecast ingestion and timing verification remain open. [CPC methodology and files](https://www.cpc.ncep.noaa.gov/products/analysis_monitoring/cdus/degree_days/index.shtml)

The April 15, 22 and 29, 2020 WPSR archive tables are downloaded by the same public command. Each report contributes the current and previous commercial crude stocks values. The daily audit admits only release dates strictly earlier than the decision date. It preserves the original archive bytes and leaves exact intraday `available_at` empty.

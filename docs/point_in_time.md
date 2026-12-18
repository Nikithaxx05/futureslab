# Point-in-time selection

| Timestamp | Purpose |
|---|---|
| Event | When an observation was recorded or its period closed |
| Availability | Earliest defensible release of that particular vintage |
| Ingestion | When the system could first retrieve the row |

Market mode requires a documented availability timestamp. System mode additionally requires an eligible ingestion timestamp and can use snapshot observations without historical availability from the moment they were retrieved. DuckDB ranks eligible vintages only after filtering. One row survives per series and event. The [SQL example](../sql/as_of.sql) returns the first inventory vintage even though the fixture already contains the later revision.

Futures decisions use a fixed lag from the market settlement barrier. Daily signals see only session rows known by that cutoff. Exchange-local sessions must come from the provider. Convert local timestamps with the appropriate IANA zone before importing, resolving ambiguous DST times with provider offsets.

```mermaid
flowchart LR
    A[Observation period] --> B[Decision before publication]
    B --> C[Original publication]
    C --> D[Decision between releases]
    D --> E[Revision]
```

At the first decision there is no eligible value. At the second decision only the original value qualifies.

The feature join keeps every decision row, including duplicate timestamps and decisions with no available observation. It uses a lateral DuckDB join which picks the newest eligible event and its eligible vintage for each requested series. Market-mode joins produce nulls for snapshot-only NOAA and EIA histories.

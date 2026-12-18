# Implementation plan

1. Verify source access and record restrictions.
2. Build immutable snapshots, validated partitions and point-in-time queries. Accept only UTC-normalizable timestamps with offsets.
3. Build contract eligibility, roll rules and analytical series. Execute settlement-derived targets at the following settlement and reconcile P&L by contract.
4. Exercise the offline pipeline, inject bad data, measure workloads and document the research boundaries.
5. Commit reviewed source and publish to GitHub when account access permits.

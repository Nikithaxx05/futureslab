# Final technical audit

## Verified locally

- The offline pipeline ingests source fixture bytes through the same normalization path as licensed quote files, quarantines an intentional negative-volume record, constructs term structures, and writes prices, roll records, P&L and transaction ledgers.
- The controlled final-vintage join disagrees with the point-in-time join at two of three decisions. A separate join regression checks unmatched and duplicate decision rows.
- A same-contract mark test reconciles a 40-unit gain to 37.75 after fees. A separate test checks that a 20-unit difference across contracts adds zero gross P&L when both underlying prices are flat.
- The adapter processed the downloaded NOAA archive. Historical publication timestamps are absent, so market-mode queries cannot use these rows. The EIA workflow has a mocked response test.
- The repository excludes local data, virtual environments, credentials and generated user outputs. The MIT license covers the code. Review provider permissions before redistributing imported user data.

## Open or unverified

- No verified licensed individual-expiry sample, delisted-contract coverage or point-in-time contract master. Missing contracts and survivorship could alter curves.
- No exchange calendar or published timestamp audit by product. The simulator expects synchronous settlement barriers within a market and fails if a position lacks a valid mark.
- No correction cash flows, realistic fills, depth-based costs, portfolio margin, or dependence-aware empirical inference.
- Local benchmark times reflect synthetic panels and the current host. They do not predict live data performance.
- Production orchestration, row-level lineage across submitted files and atomic publication of entire gold runs remain open. Cross-file conflicting vintages are detected when loading the research panel.
- GitHub Actions configuration is included. Remote execution requires successful GitHub publication and observation of the resulting run.

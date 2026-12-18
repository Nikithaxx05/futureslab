"""Generate Phase 2 evidence from public snapshots and controlled fixtures."""

import argparse
from collections import Counter
import csv
from datetime import date, timedelta
import gzip
from io import StringIO
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import polars as pl  # noqa: E402

from futureslab.energy_case import april_2020  # noqa: E402
from futureslab.ingestion import noaa_rows  # noqa: E402
from futureslab.phase2_leakage import compare  # noqa: E402
from futureslab.storage import as_of, now, verify_snapshot  # noqa: E402

NOAA_DIGEST = "ec30ce3122a2c4c9eb9b1364783fb8d751c873f332a1359b0aaba66380ef14ba"


def weather_audit(source: Path) -> dict:
    verify_snapshot(source, NOAA_DIGEST)
    raw = source.read_bytes()
    records = list(csv.reader(StringIO(gzip.decompress(raw).decode("ascii"))))
    flags = Counter()
    for station, _, element, _, _, quality, *_ in records:
        if station == "USW00094728" and element in {"TMIN", "TMAX", "PRCP"}:
            flags[(element, bool(quality))] += 1
    derived = noaa_rows(raw, "USW00094728")
    return {
        "payload_sha256": NOAA_DIGEST,
        "raw_records": len(records),
        "raw_elements": {
            element: {
                "no_quality_flag": flags[element, False],
                "quality_flagged": flags[element, True],
            }
            for element in ("TMIN", "TMAX", "PRCP")
        },
        "derived_rows": len(derived),
        "counts_by_feature": dict(Counter(row["series"].split(":")[-1] for row in derived)),
        "duplicate_feature_keys": len(derived)
        - len({(row["series"], row["observation_date"]) for row in derived}),
    }


def render_figures(root: Path, reports: Path) -> None:
    figures = reports / "figures"
    figures.mkdir(parents=True, exist_ok=True)
    april = april_2020()
    fig, axis = plt.subplots(figsize=(7, 3.5), layout="constrained")
    dates = [row["date"] for row in april["settlements"]]
    for symbol, label in (("CLK2020", "May 2020"), ("CLM2020", "June 2020")):
        axis.plot(dates, [row.get(symbol) for row in april["settlements"]], marker="o", label=label)
    axis.axhline(0, color="0.5", linewidth=1)
    axis.set(title="NYMEX WTI around the negative May settlement", ylabel="USD per barrel")
    axis.legend()
    fig.savefig(figures / "phase2-wti-event.png", dpi=150)
    plt.close(fig)

    chosen = [
        "CPC:NEW_ENGLAND:utility_gas:HDD65",
        "CPC:SOUTH_ATLANTIC:utility_gas:HDD65",
        "CPC:WEST_NORTH_CENTRAL:utility_gas:HDD65",
    ]
    weather = (
        pl.scan_parquet(root / "silver/weather/partition=*/data.parquet")
        .filter(pl.col("series").is_in(chosen))
        .collect()
    )
    if weather.is_empty():
        raise ValueError("No CPC utility gas observations")
    fig, axis = plt.subplots(figsize=(8, 3.5), layout="constrained")
    for name in chosen:
        series = weather.filter(pl.col("series") == name).sort("event_at")
        axis.plot(
            (series["event_at"] - timedelta(days=2)).to_list(),
            series["value"].rolling_mean(7, min_samples=1).to_list(),
            label=name.split(":")[1].replace("_", " ").title(),
        )
    axis.set(
        title="NOAA CPC utility-gas-weighted heating degree days",
        ylabel="7-day mean HDD (°F-days)",
        xlabel="Observation date",
    )
    axis.legend()
    fig.savefig(figures / "phase2-regional-hdd.png", dpi=150)
    plt.close(fig)


def archived_publication_comparison(root: Path) -> dict:
    archive = pl.read_parquet(root / "silver/eia_wpsr_archive/partition=*/data.parquet")
    latest = pl.read_parquet(root / "silver/fundamentals/partition=*/data.parquet").filter(
        pl.col("series") == "WCESTUS1"
    )
    final = dict(
        zip(
            (
                latest["event_at"].dt.convert_time_zone("America/New_York").dt.date()
                - timedelta(days=1)
            ).to_list(),
            latest["value"].to_list(),
            strict=True,
        )
    )
    results = []
    for day in ("2020-04-17", "2020-04-24"):
        observed = archive.filter(pl.col("observation_date") == day).sort("release_date")
        first = observed.row(0, named=True)
        for decision in (
            first["release_date"],
            (date.fromisoformat(first["release_date"]) + timedelta(days=1)).isoformat(),
        ):
            prior = observed.filter(pl.col("release_date") < decision)
            results.append(
                {
                    "observation_date": day,
                    "first_archived_release": first["release_date"],
                    "decision_date": decision,
                    "date_only_publication_value": prior["value"][-1] if prior.height else None,
                    "revised_history_value": final[date.fromisoformat(day)],
                }
            )
    return {
        "rule": "release_date must strictly precede decision date; intraday cutoff unknown",
        "release_vintages": archive.height,
        "comparisons": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public-data", type=Path, required=True)
    parser.add_argument("--phase1-noaa", type=Path)
    parser.add_argument("--reports", type=Path, default=Path("reports"))
    args = parser.parse_args()
    args.reports.mkdir(parents=True, exist_ok=True)
    result = compare(args.public_data.parent)
    for dataset in ("fundamentals", "weather", "eia_gas_release"):
        glob = args.public_data / f"silver/{dataset}/partition=*/data.parquet"
        result[dataset] = {
            "market_rows": len(as_of(glob, now(), "market")),
            "system_rows": len(as_of(glob, now(), "system")),
        }
    if args.phase1_noaa:
        result["phase1_noaa"] = weather_audit(args.phase1_noaa)
    result["archived_wpsr"] = archived_publication_comparison(args.public_data)
    result["sources"] = json.loads((args.public_data / "sources.json").read_text())
    output = args.reports / "phase2-evidence.json"
    output.write_text(json.dumps(result, indent=2, default=str) + "\n")
    render_figures(args.public_data, args.reports)


if __name__ == "__main__":
    main()

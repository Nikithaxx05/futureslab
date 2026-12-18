"""Normalize licensed Databento CSV via an explicit definition/session crosswalk."""

import argparse
from collections import defaultdict
import csv
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from .contracts import Quote
from .ingestion import import_quotes, quote_frame, quote_from_row
from .storage import now, snapshot, utc

Key = tuple[str, str, str]
STAT_TYPES = {"3", "6", "9"}


def reference_key(row: dict[str, str]) -> Key:
    return row["publisher_id"], row["instrument_id"], row["ts_ref"]


def normalize(
    statistics: Path, crosswalk: Path, allowed_flags: set[str], retrieved: datetime
) -> list[Quote]:
    if not allowed_flags:
        raise ValueError("Supply the reviewed set of settlement flags")
    references: dict[Key, dict[str, str]] = {}
    with crosswalk.open(newline="") as stream:
        for row in csv.DictReader(stream):
            key = reference_key(row)
            if key in references:
                raise ValueError(f"Duplicate Databento crosswalk entry: {key}")
            references[key] = row
    events: dict[Key, dict[datetime, dict[str, str]]] = defaultdict(dict)
    with statistics.open(newline="") as stream:
        for row in csv.DictReader(stream):
            key = reference_key(row)
            kind = row["stat_type"]
            if key not in references or kind not in STAT_TYPES:
                continue
            if row["update_action"] != "1":
                raise ValueError(f"Unsupported Databento statistic update: {key}")
            if kind == "3" and row["stat_flags"] not in allowed_flags:
                continue
            available = utc(row["ts_recv"])
            value = row["price"] if kind == "3" else row["quantity"]
            fields = events[key].setdefault(available, {})
            if kind in fields and fields[kind] != value:
                raise ValueError(f"Conflicting source statistics at {key}, {available}")
            fields[kind] = value

    quotes = []
    for key, timeline in events.items():
        state: dict[str, str] = {}
        for available, values in sorted(timeline.items()):
            state.update(values)
            if "3" not in state:
                continue
            quote = quote_from_row(
                references[key]
                | {
                    "settlement": state["3"],
                    "volume": state.get("6"),
                    "open_interest": state.get("9"),
                    "available_at": available,
                    "ingested_at": retrieved,
                    "revision": available.isoformat(),
                }
            )
            if quote.event_at > available or available > retrieved:
                raise ValueError(f"Invalid event/publication/retrieval ordering for {key}")
            quotes.append(quote)
    if not quotes:
        raise ValueError("No matching Databento settlements")
    return quotes


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--statistics", type=Path, required=True)
    parser.add_argument("--crosswalk", type=Path, required=True)
    parser.add_argument("--settlement-flags", nargs="+", required=True)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    args = parser.parse_args()
    retrieved = now()
    digest = snapshot(
        args.data_dir, "databento_statistics", args.statistics.read_bytes(), retrieved
    )
    # Use the original retrieval when retrying an identical raw download.
    import json

    manifest = args.data_dir / "bronze" / "databento_statistics" / digest / "manifest.json"
    retrieved = utc(json.loads(manifest.read_text())["retrieved_at"])
    reference = snapshot(
        args.data_dir, "databento_crosswalk", args.crosswalk.read_bytes(), retrieved
    )
    quotes = normalize(args.statistics, args.crosswalk, set(args.settlement_flags), retrieved)
    with TemporaryDirectory() as work:
        source = Path(work) / "normalized.parquet"
        import polars as pl

        quote_frame(quotes).with_columns(
            pl.lit(digest).alias("statistics_sha256"),
            pl.lit(reference).alias("crosswalk_sha256"),
        ).write_parquet(source)
        print(f"Imported {import_quotes(args.data_dir, source)} Databento quote vintages")


if __name__ == "__main__":
    main()

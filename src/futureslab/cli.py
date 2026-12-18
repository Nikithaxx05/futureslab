"""Command-line entry point."""

import argparse
from datetime import date
import json
import os
from pathlib import Path
import tomllib

from .ingestion import fundamentals, import_quotes, load_quotes, weather
from .research import demo, run_research
from .storage import atomic, now


def main() -> None:
    parser = argparse.ArgumentParser(prog="futureslab")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--config", type=Path)
    sub = parser.add_subparsers(dest="command", required=True)
    ingest = sub.add_parser("ingest")
    ingest.add_argument("--source", required=True, choices=["futures", "fundamentals", "weather"])
    ingest.add_argument("--file", type=Path)
    ingest.add_argument("--station", default="USW00094728")
    ingest.add_argument("--series", default="PET.WCESTUS1.W")
    ingest.add_argument("--unit", default="Thousand Barrels")
    sub.add_parser("demo")
    sub.add_parser("report")
    for command in ("validate", "build-continuous", "build-curves", "build-features", "backtest"):
        task = sub.add_parser(command)
        task.add_argument("--dataset", choices=["futures", "synthetic_futures"], default="futures")
        task.add_argument("--market", action="append", help="Exchange and root, such as SIM:SIM0")
        task.add_argument("--start", type=date.fromisoformat)
        task.add_argument("--end", type=date.fromisoformat)
        task.add_argument("--roll", choices=["calendar", "volume", "open_interest"])
        task.add_argument("--mode", choices=["market", "system"], default="market")
        task.add_argument("--strategy", choices=["carry", "momentum", "long"], default="carry")
    args = parser.parse_args()
    settings = tomllib.loads(args.config.read_text()) if args.config else {}
    root = args.data_dir
    try:
        if args.command == "demo":
            value = demo(root)
            atomic(root / "demo-summary.json", json.dumps(value, indent=2).encode())
            print(f"Offline demonstration written to {root}")
        elif args.command == "report":
            print((root / "demo-summary.json").read_text())
        elif args.command == "ingest":
            if args.source == "futures":
                if args.file is None:
                    raise ValueError("Futures ingestion requires --file")
                count = import_quotes(root, args.file)
            elif args.source == "weather":
                count = weather(root, args.station, args.file)
            else:
                key = os.environ.get("EIA_API_KEY")
                if not key:
                    raise ValueError("Set EIA_API_KEY to fetch EIA series")
                count = fundamentals(root, key, args.series, args.unit)
            print(f"Ingested {count} {args.source} observations")
        else:
            quotes = [
                q
                for q in load_quotes(root, args.dataset)
                if (not args.start or q.session >= args.start)
                and (not args.end or q.session <= args.end)
                and (not args.market or f"{q.contract.exchange}:{q.contract.root}" in args.market)
            ]
            if not quotes:
                raise ValueError("No quotes match the requested filters")
            if args.command == "validate":
                latest = max(q.available_at for q in quotes)
                print(
                    json.dumps(
                        {
                            "quotes": len(quotes),
                            "latest_availability": str(latest),
                            "age_seconds": (now() - latest).total_seconds(),
                        }
                    )
                )
            else:
                output = run_research(
                    root,
                    quotes,
                    args.command,
                    args.strategy,
                    args.roll or settings.get("roll", "calendar"),
                    settings.get("buffer", 5),
                    args.mode,
                    args.dataset,
                )
                print(json.dumps(output))
    except (ValueError, OSError) as exc:
        if args.command == "ingest":
            stamp = now().strftime("%Y%m%dT%H%M%S%f")
            atomic(
                root / "monitoring" / f"{stamp}.json",
                json.dumps({"time": stamp, "source": args.source, "failure": str(exc)}).encode(),
            )
        parser.exit(1, f"futureslab: {exc}\n")


if __name__ == "__main__":
    main()

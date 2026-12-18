"""Quote and optionally archive exact Databento GLBX.MDP3 energy requests."""

import argparse
from datetime import date
from decimal import Decimal
import json
import os
from pathlib import Path
import tempfile

import httpx

API = "https://hist.databento.com/v0"
SYMBOLS = ("CL.FUT", "NG.FUT")
SCHEMAS = ("definition", "statistics")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=date.fromisoformat, default=date(2020, 4, 1))
    parser.add_argument("--end", type=date.fromisoformat, default=date(2020, 5, 1))
    parser.add_argument("--output", type=Path, default=Path("data/private/databento"))
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--approved-usd", type=Decimal, default=Decimal("0"))
    args = parser.parse_args()
    if args.start >= args.end or not args.approved_usd.is_finite() or args.approved_usd < 0:
        parser.error("Choose an increasing interval and finite nonnegative approved cost")
    key = os.environ.get("DATABENTO_API_KEY")
    if not key:
        parser.error("Set DATABENTO_API_KEY from your Databento account")
    requests = [
        {
            "dataset": "GLBX.MDP3",
            "stype_in": "parent",
            "symbols": symbol,
            "schema": schema,
            "start": args.start.isoformat(),
            "end": args.end.isoformat(),
        }
        for symbol in SYMBOLS
        for schema in SCHEMAS
    ]
    with httpx.Client(auth=(key, ""), timeout=60) as client:
        try:
            quotes = []
            for params in requests:
                response = client.get(f"{API}/metadata.get_cost", params=params)
                response.raise_for_status()
                cost = Decimal(str(response.json()))
                if not cost.is_finite() or cost < 0:
                    raise ValueError("Invalid vendor cost estimate")
                quotes.append(cost)
            total = sum(quotes, Decimal("0"))
            print(
                json.dumps(
                    {
                        "requests": [
                            p | {"estimate_usd": str(c)}
                            for p, c in zip(requests, quotes, strict=True)
                        ],
                        "estimate_total_usd": str(total),
                    },
                    indent=2,
                )
            )
            if not args.download:
                return
            if total > args.approved_usd:
                parser.error("Vendor estimate exceeds the allowed total")
            args.output.mkdir(parents=True, exist_ok=True)
            for params in requests:
                path = args.output / (
                    f"{params['symbols']}-{params['schema']}-{args.start}-{args.end}.csv"
                )
                if path.exists():
                    continue
                with client.stream(
                    "POST",
                    f"{API}/timeseries.get_range",
                    data=params
                    | {
                        "encoding": "csv",
                        "compression": "none",
                        "pretty_px": "true",
                        "pretty_ts": "true",
                    },
                ) as response:
                    response.raise_for_status()
                    with tempfile.NamedTemporaryFile(dir=args.output, delete=False) as handle:
                        temp = Path(handle.name)
                        try:
                            for chunk in response.iter_bytes():
                                handle.write(chunk)
                            handle.close()
                            temp.replace(path)
                        finally:
                            temp.unlink(missing_ok=True)
        except httpx.HTTPError as error:
            status = (
                error.response.status_code if isinstance(error, httpx.HTTPStatusError) else None
            )
            parser.exit(1, f"Databento request failed ({type(error).__name__}, status={status})\n")


if __name__ == "__main__":
    main()

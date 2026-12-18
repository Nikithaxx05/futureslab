"""Measure synthetic pipeline stages using local wall-clock timing."""

from importlib.metadata import version
import json
from pathlib import Path
import platform
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

import duckdb

from futureslab.backtesting import backtest
from futureslab.continuous import RollRule, build_continuous, curve, sessions
from futureslab.ingestion import import_quotes, load_quotes, quote_frame
from futureslab.research import fixtures, leakage
from futureslab.storage import as_of, utc


def measure(action, repetitions=5):
    action()
    samples = []
    for _ in range(repetitions):
        start = perf_counter()
        action()
        samples.append(round((perf_counter() - start) * 1000, 3))
    return {
        "median_ms": median(samples),
        "min_ms": min(samples),
        "max_ms": max(samples),
        "samples_ms": samples,
    }


def main():
    report = {
        "workload": "synthetic quote panels; one warm-up, five measured repetitions",
        "platform": platform.platform(),
        "python": platform.python_version(),
        "packages": {k: version(k) for k in ("duckdb", "polars", "numpy", "xarray")},
        "workloads": [],
    }
    for months, markets in [(6, 2), (36, 8)]:
        with TemporaryDirectory() as temp:
            path = Path(temp)
            source = path / "quotes.parquet"
            quotes = fixtures(months, markets)
            quote_frame(quotes).write_parquet(source)
            independent = 0

            def ingest():
                nonlocal independent
                independent += 1
                return import_quotes(path / str(independent), source)

            ingest()
            dirs = sessions(quotes)
            leakage(path)
            observation_path = path / "silver/synthetic_fundamentals/partition=fixture/data.parquet"
            panel = next((path / "1").glob("silver/futures/partition=*/data.parquet"))
            with duckdb.connect() as db:
                stages = {
                    "ingest": measure(ingest),
                    "deduplicate": measure(lambda: load_quotes(path / "1", "futures")),
                    "session_availability": measure(lambda: sessions(quotes)),
                    "continuous": measure(
                        lambda: [build_continuous(d, RollRule()) for d in dirs.values()]
                    ),
                    "curves": measure(lambda: [curve(d, 5) for ds in dirs.values() for d in ds]),
                    "backtest": measure(
                        lambda: [backtest(d, RollRule(), "carry") for d in dirs.values()]
                    ),
                    "as_of_two_vintages": measure(
                        lambda: as_of(observation_path, utc("2023-01-03T18:10:00+00:00"))
                    ),
                    "duckdb_group_by": measure(
                        lambda: db.execute(
                            "SELECT root, avg(settlement) FROM read_parquet(?) GROUP BY root",
                            [str(panel)],
                        ).fetchall()
                    ),
                }
            report["workloads"].append(
                {"quotes": len(quotes), "markets": markets, "stages": stages}
            )
    Path("reports/benchmarks.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()

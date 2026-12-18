"""Isolated synthetic Parquet, DuckDB and ledger benchmarks."""

import argparse
import json
from pathlib import Path
import platform
import resource
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

import duckdb
import polars as pl

from futureslab.backtesting import backtest
from futureslab.continuous import RollRule, build_continuous, sessions
from futureslab.research import fixtures


def measure(action):
    action()
    samples = []
    for _ in range(3):
        start = perf_counter()
        action()
        samples.append(round(1000 * (perf_counter() - start), 3))
    return {"median_ms": median(samples), "samples_ms": samples}


def execute(rows):
    with TemporaryDirectory() as work:
        path = Path(work) / "quotes.parquet"
        i = pl.int_range(0, rows, eager=True)
        frame = pl.DataFrame({"id": i // 2, "revision": i % 2, "price": (i % 23) * 0.5})
        frame.write_parquet(path, row_group_size=100_000)
        with duckdb.connect(config={"threads": 2}) as db:
            stages = {
                "parquet_write": measure(lambda: frame.write_parquet(path, row_group_size=100_000)),
                "polars_latest_revision": measure(
                    lambda: (
                        pl.scan_parquet(path)
                        .sort("revision", descending=True)
                        .unique(subset=["id"], keep="first")
                        .collect()
                    )
                ),
                "duckdb_asof_batch": measure(
                    lambda: db.execute(
                        """
                    SELECT count(value), avg(value) FROM (
                        SELECT d.id, q.price AS value
                        FROM (SELECT range AS id, range % 2 AS cutoff FROM range(?)) d
                        ASOF LEFT JOIN read_parquet(?) q
                          ON d.id = q.id AND d.cutoff >= q.revision
                    )
                    """,
                        [rows // 2, str(path)],
                    ).fetchone()
                ),
            }
        result = {"synthetic_rows": rows, "stages": stages}
        if rows == 10_000:
            quotes = fixtures(30, 4)
            panels = sessions(quotes)
            result["ledger_fixture_quotes"] = len(quotes)
            stages["session_cutoff"] = measure(lambda: sessions(quotes))
            stages["continuous"] = measure(
                lambda: [build_continuous(ds, RollRule()) for ds in panels.values()]
            )
            stages["contract_backtest"] = measure(
                lambda: [backtest(ds, RollRule(), "carry") for ds in panels.values()]
            )
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        result["peak_process_mib"] = round(rss / (1024**2 if sys.platform == "darwin" else 1024), 2)
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int)
    parser.add_argument("--hardware", default=platform.machine())
    args = parser.parse_args()
    if args.rows:
        print(json.dumps(execute(args.rows)))
        return
    results = [
        json.loads(subprocess.check_output([sys.executable, __file__, "--rows", str(size)]))
        for size in (10_000, 100_000, 1_000_000)
    ]
    print(
        json.dumps(
            {
                "method": "one warm-up, three repetitions, one process per scale; DuckDB 2 threads",
                "hardware": args.hardware,
                "platform": platform.platform(),
                "python": platform.python_version(),
                "duckdb": duckdb.__version__,
                "polars": pl.__version__,
                "results": results,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()

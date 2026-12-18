"""Offline fixtures, diagnostics and descriptive strategy evaluation."""

from dataclasses import replace
from datetime import date, datetime, time, timedelta, timezone
from math import sin, sqrt
from pathlib import Path
from typing import Any

import matplotlib
import numpy as np
import polars as pl

from .backtesting import Costs, backtest
from .continuous import RollRule, Session, build_continuous, curve, sessions
from .contracts import Contract, Quote
from .features import join_latest
from .ingestion import import_quotes, publish_observations, quote_frame
from .storage import as_of, publish

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402


def fixtures(months: int = 12, roots: int = 2) -> list[Quote]:
    start = date(2023, 1, 1)
    output = []
    for i in range(roots):
        contracts = []
        for j in range(months + 3):
            year, month = divmod(j, 12)
            expiry = date(2023 + year, month + 1, 24)
            contracts.append(
                Contract(
                    f"SIM{i}",
                    "SIM",
                    expiry.year,
                    expiry.month,
                    100.0,
                    0.05,
                    "USD",
                    expiry,
                    expiry,
                    expiry - timedelta(days=2),
                )
            )
        for offset in range(months * 30):
            day = start + timedelta(days=offset)
            if day.weekday() >= 5:
                continue
            event = datetime.combine(day, time(18), timezone.utc)
            available = event + timedelta(minutes=15)
            for c in contracts:
                maturity = (c.expiry - day).days
                if 0 <= maturity <= 145:
                    price = (
                        75
                        + i * 10
                        + sin(offset / 17 + i) * 7
                        + (sin(offset / 45 + i) * 0.07 + 0.015) * maturity
                    )
                    volume = int(1100 - abs(maturity - 45) * 7)
                    output.append(Quote(c, day, price, volume, event, available, available))
    return output


def metrics(rows: list[dict], trade_count: int) -> dict[str, Any]:
    returns = np.asarray([row["return"] for row in rows], dtype=float)
    compounded = np.r_[1.0, np.cumprod(1 + returns)]
    volatility = float(np.std(returns, ddof=1)) if len(returns) > 1 else 0.0
    return {
        "sessions": len(rows),
        "annualized_return": float(compounded[-1] ** (252 / len(rows)) - 1) if rows else None,
        "annualized_volatility": volatility * sqrt(252),
        "sharpe_rf_zero": float(np.mean(returns) / volatility * sqrt(252)) if volatility else None,
        "max_drawdown": float(np.min(compounded / np.maximum.accumulate(compounded) - 1)),
        "gross_pnl": sum(r["gross_pnl"] for r in rows),
        "net_pnl": sum(r["net_pnl"] for r in rows),
        "cost": sum(r["fees"] for r in rows),
        "turnover": sum(r["turnover_contracts"] for r in rows),
        "trade_lines": trade_count,
    }


def leakage(root: Path) -> dict:
    event = datetime(2023, 1, 3, 15, tzinfo=timezone.utc)
    first = event + timedelta(hours=3)
    revised = event + timedelta(days=2)
    rows = pl.DataFrame(
        {
            "series": ["synthetic_inventory"] * 2,
            "event_at": [event] * 2,
            "value": [10.0, -8.0],
            "unit": ["demo"] * 2,
            "available_at": [first, revised],
            "ingested_at": [first, revised],
            "vintage": ["first", "revision"],
        }
    )
    path = publish(root, "silver", "synthetic_fundamentals", "fixture", rows)
    decisions = [event + timedelta(hours=1), first + timedelta(minutes=10), revised]
    naive = [rows.sort("available_at").item(-1, "value")] * len(decisions)
    correct = [next((item[2] for item in as_of(path, timepoint)), None) for timepoint in decisions]
    return {
        "naive_final_vintage": naive,
        "point_in_time": correct,
        "changed_decisions": sum(a != b for a, b in zip(naive, correct, strict=True)),
    }


def run_research(
    root: Path,
    quotes: list[Quote],
    command: str,
    strategy: str = "carry",
    method: str = "calendar",
    buffer: int = 5,
    mode: str = "market",
    dataset: str = "futures",
) -> dict[str, Any]:
    summary: dict[str, Any] = {}
    for market, days in sessions(quotes, mode=mode).items():
        name = f"{dataset}-{market[0]}-{market[1]}-{method}-{mode}-buffer{buffer}"
        new_rule = lambda: RollRule(buffer, method)  # noqa: E731
        if command in {"demo", "build-continuous"}:
            values, rolls = build_continuous(days, new_rule())
            publish(root, "gold", "continuous", name, pl.DataFrame(values))
            if rolls:
                publish(root, "gold", "rolls", name, pl.DataFrame(rolls))
            if command == "demo":
                plot_continuous(root, name, values, rolls)
        if command in {"demo", "build-curves", "build-features"}:
            curves = [row for day in days for row in curve(day, buffer)]
            publish(root, "gold", "curves", name, pl.DataFrame(curves))
            if command == "demo" and curves:
                plot_curves(root, name, curves)
            if command in {"demo", "build-features"} and curves:
                frame = (
                    pl.DataFrame(curves)
                    .group_by("session", maintain_order=True)
                    .agg(
                        pl.col("carry").get(1, null_on_oob=True).alias("carry"),
                        pl.col("decision").first(),
                    )
                )
                sources = (
                    (
                        ("synthetic_fundamentals", ["synthetic_inventory"]),
                        ("synthetic_weather", ["synthetic:HDD18"]),
                    )
                    if dataset == "synthetic_futures"
                    else (
                        ("fundamentals", []),
                        ("weather", []),
                    )
                )
                for source, requested in sources:
                    partitions = root / "silver" / source
                    files = list(partitions.glob("partition=*/data.parquet"))
                    if files:
                        series = requested or sorted(
                            pl.scan_parquet(files).select("series").unique().collect()["series"]
                        )
                        frame = join_latest(
                            frame, partitions / "partition=*/data.parquet", series, mode
                        )
                publish(root, "gold", "features", name, frame)
        if command == "demo":
            summary[str(market)] = evaluate_demo(root, name, days, buffer)
        elif command == "backtest":
            returns, ledger = backtest(days, new_rule(), strategy)
            publish(root, "gold", "returns", f"{name}-{strategy}", pl.DataFrame(returns))
            if ledger:
                publish(root, "gold", "transactions", f"{name}-{strategy}", pl.DataFrame(ledger))
            summary[str(market)] = metrics(returns, len(ledger))
    return summary


def evaluate_demo(root: Path, name: str, days: list[Session], buffer: int) -> dict:
    # Freeze strategy definitions before splitting. Evaluate disjoint windows with warm-up.
    n = len(days)
    windows = {"train": (0, n // 2), "validation": (n // 2, 3 * n // 4), "test": (3 * n // 4, n)}
    scores: dict[str, dict[str, Any]] = {}
    for strategy in ("long", "carry", "momentum"):
        for method in ("calendar", "volume"):
            for label, costs in (
                ("base", Costs()),
                ("zero", Costs(0, 0, 0)),
                ("wide", Costs(2.5, 1, 1)),
            ):
                returns, trades = backtest(days, RollRule(buffer, method), strategy, costs)
                key = f"{strategy}-{method}-{label}"
                if label == "base":
                    publish(root, "gold", "returns", f"{name}-{key}", pl.DataFrame(returns))
                    if trades:
                        publish(root, "gold", "transactions", f"{name}-{key}", pl.DataFrame(trades))
                if key == "momentum-calendar-base":
                    plot_pnl(root, name, returns)
                scores[key] = {}
                for split, (start, end) in windows.items():
                    dates = {d.date for d in days[start:end]}
                    scores[key][split] = metrics(
                        returns[start:end], sum(t["session"] in dates for t in trades)
                    )
    scores["momentum-walk-forward"] = walk_forward(days, buffer)
    return scores


def walk_forward(days: list[Session], buffer: int) -> dict[str, Any]:
    """Score only prior rows before choosing the horizon for an isolated fold."""
    horizons = (5, 20, 60)
    candidates = {h: backtest(days, RollRule(buffer), "momentum", lookback=h)[0] for h in horizons}
    n = len(days)
    endpoints = (n // 2, 5 * n // 8, 3 * n // 4, n)
    folds = []
    for start, end in zip(endpoints[:-1], endpoints[1:], strict=True):
        if start == end:
            continue
        training = {h: sum(r["net_pnl"] for r in candidates[h][:start]) for h in horizons}
        selected = max(horizons, key=lambda h: (training[h], -h))
        result, ledger = backtest(
            days[:end],
            RollRule(buffer),
            "momentum",
            lookback=selected,
            trade_start=days[start].date,
        )
        folds.append(
            {
                "split": "test" if end == n else "validation",
                "start": days[start].date.isoformat(),
                "end": days[end - 1].date.isoformat(),
                "training_sessions": start,
                "training_net_pnl": training,
                "lookback": selected,
                "evaluation": metrics(result[start:end], len(ledger)),
            }
        )
    return {"folds": folds}


def plot_continuous(root: Path, market: str, rows: list[dict], rolls: list[dict]) -> None:
    if not rows:
        return
    fig, axis = plt.subplots(figsize=(9, 3.5), layout="constrained")
    for field in ("raw", "additive", "multiplicative"):
        axis.plot([r["session"] for r in rows], [r[field] for r in rows], label=field)
    for roll in rolls:
        axis.axvline(roll["session"], color="0.5", alpha=0.25, linewidth=0.8)
    axis.set(title="Synthetic continuous prices and roll dates", ylabel="Simulated price")
    axis.legend()
    save_figure(root, market, "continuity", fig)


def save_figure(root: Path, market: str, suffix: str, fig: Any) -> None:
    dest = root / "figures"
    dest.mkdir(exist_ok=True, parents=True)
    fig.savefig(dest / f"{market}-{suffix}.png", dpi=140)
    plt.close(fig)


def plot_curves(root: Path, market: str, rows: list[dict]) -> None:
    fig, axis = plt.subplots(figsize=(8, 3.5), layout="constrained")
    dates = sorted({row["session"] for row in rows})
    for session in dict.fromkeys(dates[i] for i in (0, len(dates) // 2, -1)):
        curve_rows = [row for row in rows if row["session"] == session]
        axis.plot(
            [r["days_to_maturity"] for r in curve_rows],
            [r["settlement"] for r in curve_rows],
            marker="o",
            label=str(session),
        )
    axis.set(
        title="Synthetic futures curves",
        xlabel="Calendar days to maturity",
        ylabel="Simulated settlement",
    )
    axis.legend()
    save_figure(root, market, "curves", fig)


def plot_pnl(root: Path, market: str, rows: list[dict]) -> None:
    fig, (pnl, drawdown) = plt.subplots(2, 1, figsize=(8, 5), sharex=True, layout="constrained")
    dates = [r["session"] for r in rows]
    pnl.plot(dates, np.cumsum([r["gross_pnl"] for r in rows]), label="Gross")
    pnl.plot(dates, np.cumsum([r["net_pnl"] for r in rows]), label="Net")
    pnl.set(title="Synthetic momentum, calendar roll", ylabel="Cumulative P&L (USD)")
    pnl.legend()
    equity = np.r_[100_000, [r["equity"] for r in rows]]
    drawdown.plot(dates, ((equity / np.maximum.accumulate(equity) - 1) * 100)[1:])
    drawdown.set(ylabel="Drawdown (%)")
    save_figure(root, market, "momentum", fig)


def demo(root: Path) -> dict:
    quotes = fixtures()
    path = root / "fixtures" / "futures.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    quote_frame(quotes).write_parquet(path)
    imported = import_quotes(root, path, "synthetic_futures")
    bad_path = path.with_name("corrupt.parquet")
    quote_frame([replace(quotes[0], volume=-1)]).write_parquet(bad_path)
    try:
        import_quotes(root, bad_path, "synthetic_invalid")
    except ValueError:
        pass
    else:
        raise AssertionError("Corruption fixture was accepted")
    observed = datetime(2023, 1, 3, tzinfo=timezone.utc)
    publish_observations(
        root,
        "synthetic_weather",
        b"fixture:hdd=8",
        [{"series": "synthetic:HDD18", "event_at": observed, "value": 8.0, "unit": "degC-day"}],
        observed + timedelta(hours=8),
    )
    return {
        "data": "synthetic",
        "quotes": imported,
        "contracts": len({q.contract for q in quotes}),
        "markets": len({q.contract.root for q in quotes}),
        "leakage": leakage(root),
        "strategies": run_research(root, quotes, "demo", dataset="synthetic_futures"),
    }

"""Controlled falsification cases for publication, liquidity, execution and rolls."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import polars as pl

from .backtesting import Costs, backtest
from .continuous import RollRule, sessions
from .energy_case import april_2020
from .features import join_latest
from .research import fixtures
from .storage import publish


def compare(root: Path) -> dict:
    start = datetime(2023, 1, 1, tzinfo=timezone.utc)
    records = []
    decisions = []
    for week in range(12):
        event = start + timedelta(days=7 * week)
        publication = event + timedelta(days=3)
        revision = event + timedelta(days=5)
        decisions.extend([event + timedelta(days=1), event + timedelta(days=4), revision])
        records.extend(
            [
                {
                    "series": "inventory",
                    "event_at": event,
                    "available_at": publication,
                    "ingested_at": publication,
                    "vintage": "initial",
                    "unit": "index",
                    "value": week + 100.0,
                },
                {
                    "series": "inventory",
                    "event_at": event,
                    "available_at": revision,
                    "ingested_at": revision,
                    "vintage": "final",
                    "unit": "index",
                    "value": week + 110.0,
                },
            ]
        )
    payload = pl.DataFrame(records)
    path = publish(root, "silver", "phase2_inventory_demo", "fixtures", payload)
    aligned = join_latest(pl.DataFrame({"decision": decisions}), path, ["inventory"], "market")
    observed = aligned["inventory"].to_list()
    final = [110.0 + week for week in range(12) for _ in range(3)]
    known_initial = [100.0 + week for week in range(12) for _ in range(3)]
    panel = fixtures(3, 1)
    market = ("SIM", "SIM0")
    original = sessions(panel)[market]
    forced = []
    for q in panel:
        day_number = (q.session - original[0].date).days
        delayed = q.available_at + timedelta(hours=12)
        forced.append(
            replace(
                q,
                volume=10_000 if q.contract.month == 1 and day_number < 10 else q.volume,
                available_at=delayed,
                ingested_at=delayed,
                revision="late",
            )
        )
    with_future = sessions(panel + forced)[market]
    lookahead_rows = [replace(q, available_at=q.event_at, ingested_at=q.event_at) for q in forced]
    lookahead = sessions(lookahead_rows)[market]

    def choices(days):
        rule = RollRule(5, "volume", 2)
        return [q.contract.symbol if (q := rule.choose(day)) else None for day in days]

    correct, extended, leaked = map(choices, (original, with_future, lookahead))
    assert correct == extended
    day0, day1 = original[:2]
    near = min(day0.known.values(), key=lambda q: q.contract.month)
    same_settlement = (
        day1.marks[near.contract.symbol].settlement - near.settlement
    ) * near.contract.multiplier
    fair, orders = backtest(original[:2], RollRule(), "long", Costs(0, 0, 0))
    return {
        "publication_and_revisions": {
            "data": "synthetic",
            "decisions": len(decisions),
            "different_from_final_observation_date_join": sum(
                a != b for a, b in zip(observed, final, strict=True)
            ),
            "prepublication_latest_value_would_change": sum(
                observed[3 * week] != known_initial[3 * week] for week in range(12)
            ),
            "revisions_would_replace_initial_in_between": sum(
                observed[3 * week + 1] != final[3 * week + 1] for week in range(12)
            ),
        },
        "liquidity": {
            "data": "synthetic",
            "decisions": len(original),
            "late_records_changed_pit_selection": sum(a != b for a, b in zip(correct, extended)),
            "misdated_records_changed_selection": sum(a != b for a, b in zip(correct, leaked)),
        },
        "execution": {
            "data": "synthetic",
            "same_settlement_gross_usd": same_settlement,
            "next_settlement_gross_usd": fair[-1]["gross_pnl"],
            "next_settlement_trades": len(orders),
        },
        "contract_switch": april_2020(),
    }

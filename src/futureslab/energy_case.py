"""Compare quoted price changes and same-contract P&L for energy futures."""

import argparse
from datetime import date
import json
from math import isfinite
from pathlib import Path

from .backtesting import backtest
from .continuous import RollRule, build_continuous, sessions
from .energy_calendar import SettlementCalendar, verify_contract
from .ingestion import load_quotes

CFTC_SOURCE = "https://www.cftc.gov/media/5296/InterimStaffReportNYMEX_WTICrudeOil/download"


def april_2020() -> dict:
    """Retrospective published facts, with no manufactured release timestamps."""
    may_before, may_after, may_expiry = 18.27, -37.63, 10.01
    spread_before, spread_after = -6.76, -58.06
    june_before, june_after = may_before - spread_before, may_after - spread_after
    naive_change = june_after - may_before
    may_move = may_after - may_before
    return {
        "source": CFTC_SOURCE,
        "scope": "published retrospective settlements and closing spreads; no liquidity panel",
        "settlements": [
            {"date": "2020-04-17", "CLK2020": may_before, "CLM2020": round(june_before, 2)},
            {"date": "2020-04-20", "CLK2020": may_after, "CLM2020": round(june_after, 2)},
            {"date": "2020-04-21", "CLK2020": may_expiry},
        ],
        "june_price_lineage": "May settlement minus the reported May-minus-June closing spread",
        "naive_roll_change_usd_per_bbl": round(naive_change, 2),
        "naive_return": naive_change / may_before,
        "roll_gap_usd_per_bbl": round(june_after - may_after, 2),
        "may_same_contract_change_usd_per_bbl": round(may_move, 2),
        "may_then_roll_gross_usd_per_contract": round(1000 * may_move, 2),
        "june_already_held_gross_usd_per_contract": round(1000 * (june_after - june_before), 2),
        "additive_previous_price_usd_per_bbl": round(may_before + june_after - may_after, 2),
        "ratio_defined": may_after > 0 and june_after > 0,
    }


def licensed_study(root: Path, calendar_path: Path) -> dict:
    quotes = load_quotes(root, "futures")
    calendar = SettlementCalendar.load(calendar_path)
    output = {}
    calendar_days = sorted(calendar.days)
    next_sessions = dict(zip(calendar_days[:-1], calendar_days[1:], strict=True))
    for market, days in sessions(quotes).items():
        panel = [q for q in quotes if (q.contract.exchange, q.contract.root) == market]
        calendar.verify_quotes(panel)
        for contract in {q.contract for q in panel}:
            verify_contract(contract, calendar)
        variants = {}
        for buffer in (3, 5, 8):
            for method in ("calendar", "volume", "open_interest"):

                def rule() -> RollRule:
                    return RollRule(buffer, method, lagged_liquidity=True)

                prices, rolls = build_continuous(days, rule())
                returns, orders = backtest(days, rule(), "long", next_sessions=next_sessions)
                variants[f"{buffer}-{method}"] = {
                    "price_history": [finite_row(row) for row in prices],
                    "rolls": [finite_row(row) for row in rolls],
                    "sum_abs_roll_gap": sum(abs(r["gap"]) for r in rolls),
                    "gross_pnl": sum(r["gross_pnl"] for r in returns),
                    "net_pnl": sum(r["net_pnl"] for r in returns),
                    "fees": sum(r["fees"] for r in returns),
                    "turnover": sum(abs(t["quantity"]) for t in orders),
                    "sample_start": date.isoformat(days[0].date),
                    "sample_end": date.isoformat(days[-1].date),
                }
        output["/".join(market)] = variants
    return output


def finite_row(row: dict) -> dict:
    return {
        key: None if isinstance(value, float) and not isfinite(value) else value
        for key, value in row.items()
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--calendar", type=Path)
    args = parser.parse_args()
    result = licensed_study(args.data_dir, args.calendar) if args.calendar else april_2020()
    print(json.dumps(result, indent=2, default=str, allow_nan=False))


if __name__ == "__main__":
    main()

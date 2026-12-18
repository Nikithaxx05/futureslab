from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import polars as pl
import pytest

from futureslab.backtesting import Costs, backtest
from futureslab.continuous import RollRule, sessions
from futureslab.energy_calendar import SettlementCalendar
from futureslab.energy_case import april_2020
from futureslab.energy_sources import CPC_REGIONS, cpc_daily, eia_history
from futureslab.ingestion import import_quotes, load_quotes, quote_frame
from futureslab.phase2_leakage import compare
from futureslab.research import fixtures
from futureslab.storage import publish, snapshot


def test_recovery_after_interrupted_parquet_write(tmp_path, monkeypatch):
    first = pl.DataFrame({"value": [1]})
    path = publish(tmp_path, "silver", "energy", "sample", first)
    committed = path.read_bytes()

    def interrupted(self, output, *args, **kwargs):
        Path(output).write_bytes(b"partial")
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(pl.DataFrame, "write_parquet", interrupted)
        with pytest.raises(KeyboardInterrupt):
            publish(tmp_path, "silver", "energy", "sample", pl.DataFrame({"value": [2]}))
    assert path.read_bytes() == committed
    assert list(path.parent.iterdir()) == [path]
    publish(tmp_path, "silver", "energy", "sample", pl.DataFrame({"value": [2]}))
    assert pl.read_parquet(path, hive_partitioning=False).item() == 2


def test_corrupted_input_and_checksum_tampering_are_detected(tmp_path):
    path = tmp_path / "source.parquet"
    quote_frame(fixtures(1, 1)).write_parquet(path)
    count = import_quotes(tmp_path, path)
    corrupt = tmp_path / "corrupt.parquet"
    corrupt.write_bytes(b"incomplete parquet")
    with pytest.raises(ValueError, match="quarantined"):
        import_quotes(tmp_path, corrupt)
    assert len(load_quotes(tmp_path, "futures")) == count
    instant = datetime(2023, 1, 1, tzinfo=timezone.utc)
    digest = snapshot(tmp_path, "source", b"before", instant)
    (tmp_path / "bronze" / "source" / digest / "payload").write_bytes(b"damaged")
    with pytest.raises(ValueError, match="checksum"):
        snapshot(tmp_path, "source", b"before", instant)


def test_lagged_open_interest_uses_previous_release_at_current_decision():
    panel = fixtures(2, 1)
    original = sessions(panel)[("SIM", "SIM0")]
    first = original[0]
    changes = [
        replace(
            q,
            open_interest=200 if q.contract.month == 2 else 100,
            revision="next_day",
            available_at=q.available_at + timedelta(hours=12),
            ingested_at=q.ingested_at + timedelta(hours=12),
        )
        for q in panel
        if q.session == first.date
    ]
    revised = sessions(panel + changes)[("SIM", "SIM0")]
    assert first.known == revised[0].known
    rule = RollRule(5, "open_interest", 1, lagged_liquidity=True)
    assert rule.choose(revised[0]).contract.month == 1
    assert rule.choose(revised[1]).contract.month == 2
    assert revised[1].known[next(iter(revised[1].known))].open_interest is None


def test_calendar_handles_nonbusiness_anchor_and_rejects_missing_session():
    # April 25, 2020 was Saturday. Supplied business dates also exclude Good Friday.
    start = date(2020, 4, 1)
    dates = [start + timedelta(days=i) for i in range(32)]
    schedule = SettlementCalendar(
        {
            d: datetime(d.year, d.month, d.day, 18, 30, tzinfo=timezone.utc)
            for d in dates
            if (d.weekday() < 5 and d != date(2020, 4, 10)) or d == date(2020, 5, 2)
        }
    )
    assert schedule.last_trade("CL", date(2020, 5, 1)) == date(2020, 4, 21)
    assert schedule.last_trade("NG", date(2020, 5, 1)) == date(2020, 4, 28)
    panel = fixtures(1, 1)
    observed = sessions(panel)[("SIM", "SIM0")][:3]
    incomplete = list(observed[0].known.values()) + list(observed[2].known.values())
    with pytest.raises(ValueError, match="Missing settlements"):
        SettlementCalendar({d.date: d.barrier for d in observed}).verify_quotes(incomplete)


def test_calendar_forces_exit_before_next_physical_risk_session():
    ds = sessions(fixtures(1, 1))[("SIM", "SIM0")]
    d0, d1, d2 = ds[:3]
    physical_risk = min(q.contract.first_notice for q in d0.known.values())
    _, trades = backtest(
        [d0, d1, d2], RollRule(), "long", Costs(0, 0, 0), next_sessions={d2.date: physical_risk}
    )
    assert trades[-1]["session"] == d2.date
    assert [t["quantity"] for t in trades] == [1, -1]


def test_april_values_reconcile_and_ratio_is_undefined():
    result = april_2020()
    assert result["roll_gap_usd_per_bbl"] == 58.06
    assert result["may_then_roll_gross_usd_per_contract"] == -55900
    assert result["june_already_held_gross_usd_per_contract"] == -4600
    assert result["naive_roll_change_usd_per_bbl"] == 2.16
    assert result["ratio_defined"] is False


def test_cpc_and_eia_schema_checks():
    cpc = "\n".join(
        [
            "Product: Daily Heating Degree Days",
            "Regions: CPC::Regions::CensusDivisions",
            "Weights: Utility Gas",
            "Region|20200101",
            *[f"{r}|10" for r in CPC_REGIONS],
        ]
    )
    assert len(cpc_daily(cpc.encode(), "UtilityGas.Heating", 2020)) == 10
    with pytest.raises(ValueError, match="product metadata"):
        cpc_daily(cpc.encode(), "Population.Heating", 2020)
    page = (
        b'<tr><td class="B6">2020-Jan</td><td class="B5">01/03</td><td class="B3">1,000</td></tr>'
    )
    assert eia_history(page, "stocks", "bbl")[0]["value"] == 1000
    with pytest.raises(ValueError, match="no usable rows"):
        eia_history(b"<p>changed layout</p>", "stocks", "bbl")


def test_expanded_nonleakage(tmp_path):
    result = compare(tmp_path)
    assert result["liquidity"]["late_records_changed_pit_selection"] == 0
    assert result["liquidity"]["misdated_records_changed_selection"] > 0
    assert result["publication_and_revisions"]["decisions"] == 36
    assert result["execution"]["next_settlement_gross_usd"] == 0


def test_databento_crosswalk_preserves_late_statistics_and_negative_settlement(tmp_path):
    from futureslab.databento_adapter import normalize

    refs = tmp_path / "references.csv"
    refs.write_text(
        "publisher_id,instrument_id,ts_ref,root,exchange,year,month,multiplier,tick,currency,"
        "last_trade,expiry,session,event_at\n"
        "1,23,apr20,CL,NYMEX,2020,5,1000,0.01,USD,2020-04-21,2020-04-21,"
        "2020-04-20,2020-04-20T18:30:00Z\n"
    )
    stats = tmp_path / "stats.csv"
    stats.write_text(
        "publisher_id,instrument_id,ts_ref,stat_type,update_action,stat_flags,ts_recv,price,quantity\n"
        "1,23,apr20,3,1,1,2020-04-20T18:35:00Z,-37.63,\n"
        "1,23,apr20,9,1,0,2020-04-21T12:00:00Z,,5413\n"
    )
    retrieved = datetime(2026, 12, 18, tzinfo=timezone.utc)
    rows = normalize(stats, refs, {"1"}, retrieved)
    assert rows[0].settlement == -37.63
    assert rows[0].open_interest is None
    assert rows[1].open_interest == 5413
    assert rows[1].available_at > rows[0].available_at
    assert all(row.ingested_at == retrieved for row in rows)


def test_backtest_rejects_missing_held_marks_and_currency_changes():
    panel = fixtures(1, 1)
    ds = sessions(panel)[("SIM", "SIM0")]
    first, second, third = ds[:3]
    front = min(first.marks.values(), key=lambda q: q.contract.month)
    symbol = front.contract.symbol
    absent = replace(third, marks={k: v for k, v in third.marks.items() if k != symbol})
    with pytest.raises(ValueError, match="Missing mark"):
        backtest([first, second, absent], RollRule(), "long")
    foreign = replace(front, contract=replace(front.contract, currency="EUR"))
    mixed = replace(third, marks=third.marks | {symbol: foreign})
    with pytest.raises(ValueError, match="Mixed currencies"):
        backtest([first, second, mixed], RollRule(), "long")
    altered = replace(front, contract=replace(front.contract, multiplier=200.0))
    changed = replace(third, marks=third.marks | {symbol: altered})
    with pytest.raises(ValueError, match="reference changed"):
        backtest([first, second, changed], RollRule(), "long")


def test_a_decision_at_the_execution_barrier_does_not_fill():
    ds = sessions(fixtures(1, 1))[("SIM", "SIM0")]
    prior = replace(ds[0], decision=ds[1].barrier)
    rows, trades = backtest([prior, ds[1]], RollRule(), "long")
    assert not trades
    assert all(r["gross_pnl"] == 0 for r in rows)


def test_two_market_rolls_have_independent_trade_ledgers():
    panels = sessions(fixtures(2, 2))
    closes = []
    for dates in panels.values():
        _, orders = backtest(dates, RollRule(), "long")
        closes.append(next(order for order in orders if order["quantity"] < 0))
    assert closes[0]["session"] == closes[1]["session"]
    assert closes[0]["contract"] != closes[1]["contract"]


def test_zero_settlement_does_not_enter_log_carry():
    from futureslab.continuous import curve

    ds = sessions(fixtures(1, 1))[("SIM", "SIM0")]
    first = ds[0]
    front = min(first.known.values(), key=lambda q: q.contract.month)
    stressed = replace(
        first, known=first.known | {front.contract.symbol: replace(front, settlement=0.0)}
    )
    assert all(row["carry"] is None for row in curve(stressed, 5))


def test_original_wpsr_vintage_keeps_release_date_without_intraday_assumption():
    from futureslab.energy_sources import archived_crude_rows

    data = (
        "STUB_1,4/17/20,4/10/20,Difference\n"
        '"Commercial (Excluding SPR)","518.640","503.618","15.022"\n'
    ).encode()
    rows = archived_crude_rows(data, date(2020, 4, 22))
    assert rows[0]["value"] == pytest.approx(518640)
    assert rows[0]["release_date"] == "2020-04-22"
    assert "available_at" not in rows[0]


def test_unavailable_session_resets_liquidity_persistence_and_cannot_build_curve():
    from futureslab.continuous import build_continuous, curve

    prior, day, later = sessions(fixtures(1, 1))[("SIM", "SIM0")][:3]
    empty = replace(day, known={})
    rule = RollRule(5, "volume", 2)
    rule.choose(prior)
    rule.count = 1
    assert rule.choose(empty) is None
    assert rule.count == 0
    assert curve(empty, 5) == []
    raw, _ = build_continuous([prior, empty, later], RollRule())
    assert len(raw) == 2


def test_reject_inconsistent_settlement_barriers_and_invalid_decision_policy():
    panel = fixtures(1, 1)
    with pytest.raises(ValueError, match="Invalid decision lag"):
        sessions(panel, lag_minutes=-1)
    delayed = replace(panel[0], event_at=panel[0].event_at + timedelta(minutes=1))
    with pytest.raises(ValueError, match="Non-synchronous"):
        sessions([delayed, *panel[1:]])


def test_no_execution_price_and_insolvent_equity_fail_closed():
    ds = sessions(fixtures(1, 1))[("SIM", "SIM0")]
    with pytest.raises(ValueError, match="No execution mark"):
        backtest([ds[0], replace(ds[1], marks={})], RollRule(), "long")
    with pytest.raises(ValueError, match="equity exhausted"):
        backtest(ds[:3], RollRule(), "long", initial=1)
    with pytest.raises(ValueError, match="Invalid transaction costs"):
        Costs(commission=-1)
    with pytest.raises(ValueError, match="Invalid backtest parameters"):
        backtest(ds, RollRule(), "long", lookback=0)


def test_reject_duplicate_feature_names_before_joining(tmp_path):
    from futureslab.features import join_latest

    decisions = pl.DataFrame({"decision": [datetime(2023, 1, 1, tzinfo=timezone.utc)]})
    with pytest.raises(ValueError, match="distinct"):
        join_latest(decisions, tmp_path / "unused.parquet", ["decision"], "market")

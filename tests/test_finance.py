from dataclasses import replace
from datetime import date, datetime, time, timedelta, timezone

import pytest
from hypothesis import given, strategies as st

from futureslab.backtesting import Costs, backtest
from futureslab.continuous import RollRule, build_continuous, curve, sessions
from futureslab.contracts import Contract, Quote


def panel(prices, *, expiry=20):
    quotes = []
    for i, (old, new) in enumerate(prices, start=2):
        day = date(2023, 1, i)
        event = datetime.combine(day, time(18), timezone.utc)
        release = event + timedelta(minutes=10)
        for month, price in enumerate((old, new), start=1):
            cutoff = date(2023, month, expiry)
            c = Contract("TEST", "SIM", 2023, month, 10, 0.1, "USD", cutoff, cutoff)
            quotes.append(Quote(c, day, price, 100, event, release, release))
    return quotes


def days(quotes):
    return sessions(quotes)["SIM", "TEST"]


def test_accounting_expected():
    pnl, ledger = backtest(days(panel([(20, 32), (21, 33), (25, 34)])), RollRule(), "long")
    assert [r["gross_pnl"] for r in pnl] == [0, 0, 40]
    assert ledger[0]["cost"] == 2.25
    assert ledger[0]["decision"] < ledger[0]["execution"]
    assert sum(r["net_pnl"] for r in pnl) == 37.75


def test_calendar_roll_excludes_cross_contract_gap():
    ds = days(panel([(20, 40)] * 7, expiry=10))
    values, rolls = build_continuous(ds, RollRule(buffer=3))
    assert rolls[0]["gap"] == 20
    assert {round(row["additive"]) for row in values} == {40}
    assert {round(row["multiplicative"]) for row in values} == {40}
    pnl, trades = backtest(ds, RollRule(buffer=3), "long", Costs(0, 0, 0))
    assert sum(r["gross_pnl"] for r in pnl) == 0
    assert {t["contract"] for t in trades} == {"TESTF2023", "TESTG2023"}
    assert all(t["session"].day < 10 for t in trades)


def test_late_volume_and_equal_volume_do_not_trigger():
    rows = panel([(20, 40)] * 3)
    updated = replace(
        rows[3],
        volume=1000,
        available_at=rows[3].available_at + timedelta(days=1),
        ingested_at=rows[3].ingested_at + timedelta(days=1),
    )
    rule = RollRule(method="volume", persistence=1)
    selected = [rule.choose(d) for d in days([*rows, updated])]
    assert all(q is not None and q.contract.month == 1 for q in selected)


def test_liquidity_persistence():
    quotes = panel([(20, 40)] * 4)
    quotes[3] = replace(quotes[3], volume=101)
    quotes[5] = replace(quotes[5], volume=101)
    rule = RollRule(method="volume", persistence=2)
    selected = [rule.choose(day) for day in days(quotes)]
    assert [q.contract.month for q in selected if q] == [1, 1, 2, 2]


def test_negative_settlement_and_missing_overlap():
    quotes = panel([(-1, 40)] * 7, expiry=10)
    output, _ = build_continuous(days(quotes), RollRule(buffer=3))
    assert output[0]["multiplicative"] is None
    assert curve(days(quotes)[0], 3)[1]["carry"] is None
    with pytest.raises(ValueError, match="overlap"):
        build_continuous(days(quotes[:10] + quotes[11:]), RollRule(buffer=3))


@given(st.integers(-100, 100), st.integers(-100, 100))
def test_cost_monotonic_and_reconciliation(a, b):
    ds = days(panel([(a, 40), (a, 40), (b, 40)]))
    free, _ = backtest(ds, RollRule(), "long", Costs(0, 0, 0))
    paid, _ = backtest(ds, RollRule(), "long")
    assert paid[-1]["gross_pnl"] == (b - a) * 10
    assert all(r["net_pnl"] == r["gross_pnl"] - r["fees"] for r in paid)
    assert sum(r["net_pnl"] for r in paid) <= sum(r["net_pnl"] for r in free)


def test_same_settlement_execution_and_zero_position():
    pnl, ledger = backtest(days(panel([(20, 20), (22, 22), (25, 25)])), RollRule(), "carry")
    assert not ledger
    assert all(r["net_pnl"] == 0 for r in pnl)


def test_warmup_updates_signals_without_opening_positions():
    ds = days(panel([(20, 25), (22, 25), (24, 25), (27, 25)]))
    rows, orders = backtest(ds, RollRule(), "momentum", lookback=1, trade_start=ds[-1].date)
    assert len(orders) == 1
    assert orders[0]["session"] == ds[-1].date
    assert all(row["gross_pnl"] == 0 for row in rows)

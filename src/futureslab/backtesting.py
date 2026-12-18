"""Daily variation margin and next-settlement execution."""

from dataclasses import dataclass
from datetime import date, datetime
import math

from .continuous import RollRule, Session, curve


@dataclass(frozen=True)
class Costs:
    commission: float = 1.25
    half_spread_ticks: float = 0.5
    slippage_ticks: float = 0.5

    def __post_init__(self) -> None:
        if not all(
            math.isfinite(x) and x >= 0
            for x in (self.commission, self.half_spread_ticks, self.slippage_ticks)
        ):
            raise ValueError("Invalid transaction costs")


def backtest(
    days: list[Session],
    rule: RollRule,
    strategy: str,
    costs: Costs = Costs(),
    units: int = 1,
    lookback: int = 20,
    initial: float = 100_000,
    trade_start: date | None = None,
    next_sessions: dict[date, date] | None = None,
) -> tuple[list[dict], list[dict]]:
    if strategy not in {"carry", "momentum", "long"} or lookback < 1 or units < 1 or initial <= 0:
        raise ValueError("Invalid backtest parameters")
    currencies = {q.contract.currency for day in days for q in day.marks.values()}
    if len(currencies) > 1:
        raise ValueError("Mixed currencies require an FX model")
    previous = None
    pending: dict[str, int] = {}
    decision: datetime | None = None
    holdings: dict[str, int] = {}
    history: list[float] = []
    prior_signal_contract: str | None = None
    results: list[dict] = []
    ledger: list[dict] = []
    equity = initial
    for day in days:
        gross = 0.0
        if previous is not None:
            for symbol, quantity in holdings.items():
                current = day.marks.get(symbol)
                if current is None or not current.contract.eligible(day.date, 0):
                    raise ValueError(f"Missing mark or delivery-risk breach: {symbol}, {day.date}")
                old = previous.marks[symbol]
                if old.contract != current.contract:
                    raise ValueError(f"Contract reference changed for {symbol}")
                gross += (
                    quantity * current.contract.multiplier * (current.settlement - old.settlement)
                )
        fees = 0.0
        traded = 0
        if (
            decision is not None
            and decision < day.barrier
            and (trade_start is None or day.date >= trade_start)
        ):
            for symbol in sorted(holdings.keys() | pending.keys()):
                quantity = pending.get(symbol, 0)
                mark = day.marks.get(symbol)
                if mark is None:
                    raise ValueError(f"No execution mark for {symbol} on {day.date}")
                next_day = next_sessions.get(day.date) if next_sessions is not None else None
                if not mark.contract.eligible(day.date, rule.buffer) or (
                    next_day is not None and not mark.contract.eligible(next_day, 0)
                ):
                    quantity = 0
                change = quantity - holdings.get(symbol, 0)
                if change:
                    contract = mark.contract
                    fee = abs(change) * (
                        costs.commission
                        + (costs.half_spread_ticks + costs.slippage_ticks)
                        * contract.tick
                        * contract.multiplier
                    )
                    fees += fee
                    traded += abs(change)
                    ledger.append(
                        {
                            "session": day.date,
                            "contract": symbol,
                            "quantity": change,
                            "decision": decision,
                            "execution": day.barrier,
                            "price": mark.settlement,
                            "cost": fee,
                        }
                    )
                if quantity:
                    holdings[symbol] = quantity
                else:
                    holdings.pop(symbol, None)
        elif holdings and any(
            not day.marks[s].contract.eligible(day.date, rule.buffer) for s in holdings
        ):
            raise ValueError("No timely exit decision before delivery buffer")
        net = gross - fees
        if equity <= 0:
            raise ValueError("Portfolio equity exhausted")
        rate = net / equity
        equity += net
        notionals = [
            q * day.marks[s].settlement * day.marks[s].contract.multiplier
            for s, q in holdings.items()
        ]
        results.append(
            {
                "session": day.date,
                "gross_pnl": gross,
                "net_pnl": net,
                "fees": fees,
                "equity": equity,
                "return": rate,
                "turnover_contracts": traded,
                "gross_exposure": sum(map(abs, notionals)),
                "net_exposure": sum(notionals),
            }
        )
        next_quote = rule.choose(day)
        if previous is not None and prior_signal_contract:
            a = previous.known.get(prior_signal_contract)
            b = day.known.get(prior_signal_contract)
            if a and b:
                history.append((b.settlement - a.settlement) * b.contract.multiplier)
            else:
                history.clear()
        if strategy == "carry":
            chain = curve(day, rule.buffer)
            signal = chain[1]["carry"] if len(chain) > 1 else None
        elif strategy == "momentum":
            signal = sum(history[-lookback:]) if len(history) >= lookback else None
        else:
            signal = 1.0
        size = units * ((signal > 0) - (signal < 0)) if signal is not None else 0
        prior_signal_contract = next_quote.contract.symbol if next_quote is not None else None
        pending = {prior_signal_contract: size} if prior_signal_contract and size else {}
        decision = day.decision
        previous = day
    return results, ledger

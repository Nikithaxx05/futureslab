"""Session-scoped PIT quote selection, term structures, and analytical rolls."""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from math import log

from .contracts import Quote

Market = tuple[str, str]


@dataclass(frozen=True)
class Session:
    date: date
    decision: datetime
    barrier: datetime
    marks: dict[str, Quote]
    known: dict[str, Quote]
    prior_known: dict[str, Quote] = field(default_factory=dict)


def sessions(
    quotes: list[Quote], lag_minutes: int = 60, mode: str = "market"
) -> dict[Market, list[Session]]:
    if lag_minutes < 0 or mode not in {"market", "system"}:
        raise ValueError("Invalid decision lag or availability mode")
    grouped: dict[tuple[Market, date], list[Quote]] = defaultdict(list)
    result: dict[Market, list[Session]] = defaultdict(list)
    for quote in quotes:
        contract = quote.contract
        grouped[(contract.exchange, contract.root), quote.session].append(quote)
    previous: dict[Market, list[Quote]] = {}
    for (market, day), records in sorted(grouped.items()):
        events = {q.event_at for q in records}
        if len(events) != 1:
            raise ValueError(f"Non-synchronous settlement marks for {market} {day}")
        barrier = events.pop()
        decision = barrier + timedelta(minutes=lag_minutes)
        marks: dict[str, Quote] = {}
        known: dict[str, Quote] = {}
        for q in sorted(records, key=lambda x: (x.available_at, x.ingested_at, x.revision)):
            symbol = q.contract.symbol
            marks.setdefault(symbol, q)
            if q.available_at <= decision and (mode == "market" or q.ingested_at <= decision):
                known[symbol] = q
        prior_known = {
            q.contract.symbol: q
            for q in previous.get(market, [])
            if q.available_at <= decision and (mode == "market" or q.ingested_at <= decision)
        }
        result[market].append(Session(day, decision, barrier, marks, known, prior_known))
        previous[market] = sorted(
            records, key=lambda q: (q.available_at, q.ingested_at, q.revision)
        )
    return dict(result)


def eligible(session: Session, buffer: int) -> list[Quote]:
    return sorted(
        (q for q in session.known.values() if q.contract.eligible(session.date, buffer)),
        key=lambda q: (q.contract.year, q.contract.month),
    )


def curve(session: Session, buffer: int) -> list[dict]:
    chain = eligible(session, buffer)
    if not chain:
        return []
    front = chain[0]
    rows = []
    for quote in chain:
        span = (quote.contract.expiry - front.contract.expiry).days
        spread = quote.settlement - front.settlement
        carry = None
        if span > 0 and min(quote.settlement, front.settlement) > 0:
            carry = 365 / span * log(front.settlement / quote.settlement)
        rows.append(
            {
                "session": session.date,
                "decision": session.decision,
                "contract": quote.contract.symbol,
                "root": quote.contract.root,
                "exchange": quote.contract.exchange,
                "settlement": quote.settlement,
                "days_to_maturity": (quote.contract.expiry - session.date).days,
                "spread": spread,
                "slope": spread / span if span > 0 else None,
                "carry": carry,
                "regime": "contango" if spread > 0 else "backwardation" if spread < 0 else "flat",
            }
        )
    return rows


@dataclass
class RollRule:
    buffer: int = 5
    method: str = "calendar"
    persistence: int = 2
    active: str | None = None
    candidate: str | None = None
    count: int = 0
    lagged_liquidity: bool = False

    def choose(self, session: Session) -> Quote | None:
        if self.buffer < 0 or self.persistence < 1:
            raise ValueError("Invalid roll settings")
        if self.method not in {"calendar", "volume", "open_interest"}:
            raise ValueError("Unknown roll method")
        chain = eligible(session, self.buffer)
        if not chain:
            self.candidate, self.count = None, 0
            return None
        current = next((q for q in chain if q.contract.symbol == self.active), None)
        if current is None or self.method == "calendar":
            self.active = chain[0].contract.symbol
            self.candidate, self.count = None, 0
            return chain[0]
        index = chain.index(current)
        successor = chain[index + 1] if index + 1 < len(chain) else None
        if self.lagged_liquidity:
            old_stat = session.prior_known.get(current.contract.symbol)
            new_stat = session.prior_known.get(successor.contract.symbol) if successor else None
        else:
            old_stat, new_stat = current, successor
        old_activity = getattr(old_stat, self.method, None)
        new_activity = getattr(new_stat, self.method, None)
        if (
            successor
            and new_activity is not None
            and old_activity is not None
            and (new_activity > old_activity)
        ):
            symbol = successor.contract.symbol
            self.count = self.count + 1 if self.candidate == symbol else 1
            self.candidate = symbol
            if self.count >= self.persistence:
                self.active = symbol
                self.candidate, self.count = None, 0
                return successor
        else:
            self.candidate, self.count = None, 0
        return current


def build_continuous(days: list[Session], rule: RollRule) -> tuple[list[dict], list[dict]]:
    rows: list[dict] = []
    rolls: list[dict] = []
    old = None
    for session in days:
        quote = rule.choose(session)
        if quote is None:
            continue
        symbol = quote.contract.symbol
        gap = 0.0
        ratio = 1.0
        if old is not None and symbol != old:
            overlap = session.known.get(old)
            if overlap is None:
                raise ValueError(
                    f"No eligible information for overlap {old}/{symbol} on {session.date}"
                )
            gap = quote.settlement - overlap.settlement
            ratio = (
                quote.settlement / overlap.settlement
                if min(quote.settlement, overlap.settlement) > 0
                else float("nan")
            )
            rolls.append(
                {
                    "session": session.date,
                    "decision": session.decision,
                    "old": old,
                    "new": symbol,
                    "gap": gap,
                    "ratio": ratio,
                    "new_volume": quote.volume,
                    "old_volume": overlap.volume,
                    "method": rule.method,
                }
            )
        rows.append(
            {
                "session": session.date,
                "contract": symbol,
                "raw": quote.settlement,
                "gap": gap,
                "ratio": ratio,
            }
        )
        old = symbol
    total_gap, total_ratio = 0.0, 1.0
    for row in reversed(rows):
        row["additive"] = row["raw"] + total_gap
        row["multiplicative"] = (
            row["raw"] * total_ratio if total_ratio == total_ratio and row["raw"] > 0 else None
        )
        total_gap += row["gap"]
        total_ratio *= row["ratio"]
    return rows, rolls

"""Calendar validation for deliverable NYMEX CL and NG outright contracts."""

from bisect import bisect_left
import csv
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from .contracts import Contract, Quote
from .storage import utc

# CME contract specifications. Product economics may require versioning for older eras.
PRODUCTS = {"CL": (1000.0, 0.01), "NG": (10000.0, 0.001)}


@dataclass(frozen=True)
class SettlementCalendar:
    """Explicit reference schedule, including early settlements, supplied by the user."""

    days: dict[date, datetime]

    @classmethod
    def load(cls, path: Path) -> "SettlementCalendar":
        days = {}
        with path.open(newline="") as stream:
            for row in csv.DictReader(stream):
                day = date.fromisoformat(row["session"])
                if day in days:
                    raise ValueError(f"Duplicate calendar session {day}")
                days[day] = utc(row["settlement_at"])
        if not days:
            raise ValueError("Schedule has no sessions")
        return cls(days)

    def verify_quotes(self, quotes: list[Quote]) -> None:
        if not quotes:
            raise ValueError("No quotes to check against the calendar")
        observed = {q.session for q in quotes}
        first, last = min(observed), max(observed)
        for quote in quotes:
            if self.days.get(quote.session) != quote.event_at:
                raise ValueError(f"Missing calendar date or mismatched cutoff: {quote.session}")
        missing = sorted(day for day in self.days if first <= day <= last and day not in observed)
        if missing:
            raise ValueError(f"Missing settlements for expected sessions: {missing[:5]}")

    def last_trade(self, root: str, delivery: date) -> date:
        """Apply product rules to an explicitly curated CME business-day schedule."""
        if delivery.day != 1 or root not in PRODUCTS:
            raise ValueError("Expected first day of a CL or NG delivery month")
        sessions = sorted(self.days)
        anchor = delivery
        if root == "CL":
            from datetime import timedelta

            twenty_fifth = (delivery - timedelta(days=1)).replace(day=25)
            index = bisect_left(sessions, twenty_fifth)
            anchor = (
                (twenty_fifth if twenty_fifth in self.days else sessions[index - 1])
                if index
                else twenty_fifth
            )
        cutoff = bisect_left(sessions, anchor) - 3
        if cutoff < 0 or sessions[-1] < delivery:
            raise ValueError("Calendar does not bracket the delivery rule")
        return sessions[cutoff]


def verify_contract(contract: Contract, calendar: SettlementCalendar) -> None:
    if contract.exchange != "NYMEX" or contract.root not in PRODUCTS:
        raise ValueError("Expected deliverable NYMEX CL or NG")
    if (contract.multiplier, contract.tick) != PRODUCTS[
        contract.root
    ] or contract.currency != "USD":
        raise ValueError(f"Unexpected economics for {contract.symbol}")
    actual = calendar.last_trade(contract.root, date(contract.year, contract.month, 1))
    if actual != contract.last_trade:
        raise ValueError(f"Vendor last trade differs from CME schedule rule: {contract.symbol}")

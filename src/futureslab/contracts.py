"""Contract reference data and daily observations."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from math import isfinite

MONTHS = "FGHJKMNQUVXZ"


@dataclass(frozen=True)
class Contract:
    root: str
    exchange: str
    year: int
    month: int
    multiplier: float
    tick: float
    currency: str
    last_trade: date
    expiry: date
    first_notice: date | None = None

    def __post_init__(self) -> None:
        if not (1 <= self.month <= 12 and 1900 <= self.year <= 2200):
            raise ValueError("Invalid delivery month or year")
        if not self.root.isalnum() or not self.exchange or not self.currency:
            raise ValueError("Invalid contract identity")
        if not all(isfinite(x) and x > 0 for x in (self.tick, self.multiplier)):
            raise ValueError("Tick and multiplier must be finite and positive")
        if self.last_trade > self.expiry or (
            self.first_notice is not None and self.first_notice > self.expiry
        ):
            raise ValueError("Invalid expiry or delivery dates")

    @property
    def symbol(self) -> str:
        return f"{self.root}{MONTHS[self.month - 1]}{self.year}"

    def eligible(self, session: date, buffer: int) -> bool:
        risk = min(self.last_trade, self.first_notice or self.last_trade)
        return session < risk - timedelta(days=buffer)


@dataclass(frozen=True)
class Quote:
    contract: Contract
    session: date
    settlement: float
    volume: int | None
    event_at: datetime
    available_at: datetime
    ingested_at: datetime
    revision: str = "initial"
    open_interest: int | None = None
    open: float | None = None
    high: float | None = None
    low: float | None = None
    close: float | None = None

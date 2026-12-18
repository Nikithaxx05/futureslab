"""Integrity checks and structured quarantine."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import timedelta
from math import isfinite

from .contracts import Quote
from .storage import now, utc


@dataclass(frozen=True)
class Finding:
    dataset: str
    run_id: str
    rule: str
    severity: str
    count: int
    examples: list[str]
    detected_at: str
    threshold: str
    resolution: str


def validate(
    quotes: list[Quote], run_id: str, late_days: int = 7, move_fraction: float = 0.3
) -> tuple[list[Quote], list[Finding]]:
    accepted = []
    issues: dict[tuple[str, str, str], list[str]] = defaultdict(list)
    groups: dict[tuple, set[Quote]] = defaultdict(set)
    last: dict[tuple, Quote] = {}
    seen: set[Quote] = set()
    for quote in quotes:
        groups[
            quote.contract.exchange,
            quote.contract.symbol,
            quote.session,
            quote.available_at,
            quote.revision,
        ].add(quote)

    def issue(quote: Quote, rule: str, severity: str, threshold: str) -> None:
        issues[rule, severity, threshold].append(f"{quote.contract.symbol}/{quote.session}")

    for key, values in sorted(groups.items(), key=lambda item: (item[0][2], str(item[0]))):
        for quote in values:
            if len(values) > 1:
                issue(quote, "conflicting_revision", "error", "zero conflicts")
                continue
            ohlc = (quote.open, quote.high, quote.low, quote.close)
            try:
                valid_time = (
                    utc(quote.event_at) <= utc(quote.available_at) <= utc(quote.ingested_at)
                )
            except ValueError:
                valid_time = False
            if not valid_time:
                issue(
                    quote, "timestamp_order", "error", "event ≤ available ≤ ingested, with offsets"
                )
            elif quote.session > quote.contract.last_trade:
                issue(quote, "post_last_trade", "error", "session ≤ last trade")
            elif not isfinite(quote.settlement):
                issue(quote, "nonfinite_price", "error", "finite settlement")
            elif (quote.volume is not None and quote.volume < 0) or (
                quote.open_interest is not None and quote.open_interest < 0
            ):
                issue(quote, "negative_activity", "error", "volume and OI ≥ 0")
            elif any(x is not None for x in ohlc) and (
                quote.low is None
                or quote.high is None
                or any(
                    x is not None and (not isfinite(x) or not quote.low <= x <= quote.high)
                    for x in ohlc
                )
            ):
                issue(quote, "invalid_ohlc", "error", "low ≤ open/close ≤ high")
            else:
                market = key[:2]
                prior = last.get(market)
                if prior and prior.session < quote.session:
                    scale = abs(prior.settlement)
                    if scale and abs(quote.settlement - prior.settlement) > scale * move_fraction:
                        issue(quote, "large_move", "warning", str(move_fraction))
                    if quote.session - prior.session > timedelta(days=4):
                        issue(quote, "session_gap", "warning", ">4 calendar days")
                    if prior.contract.currency != quote.contract.currency:
                        issue(quote, "currency_change", "warning", "constant quoted currency")
                if quote.ingested_at - quote.available_at > timedelta(days=late_days):
                    issue(quote, "late_arrival", "warning", str(late_days))
                accepted.append(quote)
                last[market] = quote
    for quote in quotes:
        if quote in seen:
            issue(quote, "duplicate", "warning", "unique observation")
        seen.add(quote)
    timestamp = now().isoformat()
    return accepted, [
        Finding(
            "futures",
            run_id,
            rule,
            severity,
            len(rows),
            rows[:5],
            timestamp,
            threshold,
            "Verify provider files and timestamps before reimport.",
        )
        for (rule, severity, threshold), rows in sorted(issues.items())
    ]

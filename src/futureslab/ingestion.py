"""Licensed quote files, NOAA station observations, and EIA snapshots."""

from dataclasses import asdict
from datetime import date, datetime, time, timezone
import csv
import gzip
from io import BytesIO, StringIO
import json
from pathlib import Path
import re
from typing import Any

import httpx
import polars as pl
import xarray as xr

from .contracts import Contract, Quote
from .quality import validate
from .storage import atomic, now, publish, snapshot, utc

DATES = ("last_trade", "expiry", "first_notice")
TIMES = ("event_at", "available_at", "ingested_at")


def quote_from_row(row: dict[str, Any]) -> Quote:
    def day(key: str) -> date:
        return date.fromisoformat(str(row[key]))

    contract = Contract(
        str(row["root"]),
        str(row["exchange"]),
        int(row["year"]),
        int(row["month"]),
        float(row["multiplier"]),
        float(row["tick"]),
        str(row["currency"]),
        day("last_trade"),
        day("expiry"),
        day("first_notice") if row.get("first_notice") else None,
    )
    if row.get("symbol") not in (None, contract.symbol):
        raise ValueError("Contract identifier disagrees with delivery metadata")
    optional = {
        name: float(row[name])
        for name in ("open", "high", "low", "close")
        if row.get(name) is not None
    }
    oi = row.get("open_interest")
    return Quote(
        contract,
        day("session"),
        float(row["settlement"]),
        None if row["volume"] is None else int(row["volume"]),
        utc(row["event_at"]),
        utc(row["available_at"]),
        utc(row["ingested_at"]),
        str(row.get("revision") or "initial"),
        None if oi is None else int(oi),
        **optional,
    )


def quote_frame(quotes: list[Quote]) -> pl.DataFrame:
    rows = []
    for quote in quotes:
        row = asdict(quote)
        contract = row.pop("contract")
        rows.append(row | contract | {"symbol": quote.contract.symbol})
    return pl.DataFrame(rows)


def import_quotes(root: Path, path: Path, dataset: str = "futures") -> int:
    payload = path.read_bytes()
    retrieved = now()
    digest = snapshot(root, dataset, payload, retrieved)
    manifest_path = root / "bronze" / dataset / digest / "manifest.json"
    retrieved = utc(json.loads(manifest_path.read_text())["retrieved_at"])
    try:
        frame = (
            pl.read_parquet(BytesIO(payload))
            if path.suffix == ".parquet"
            else pl.read_csv(BytesIO(payload), infer_schema=False)
        )
    except pl.exceptions.PolarsError as error:
        atomic(root / "quarantine" / dataset / f"{digest}.bin", payload)
        raise ValueError(f"Unreadable futures file quarantined ({digest})") from error
    quotes = []
    rejected = []
    for row in frame.iter_rows(named=True):
        try:
            row["ingested_at"] = row.get("ingested_at") or retrieved
            quotes.append(quote_from_row(row))
        except (ValueError, KeyError, TypeError, OverflowError) as error:
            rejected.append({"rule": "schema", "error": str(error), "row": row})
    accepted, findings = validate(quotes, digest)
    diagnostic = {
        "dataset": dataset,
        "run_id": digest,
        "received": frame.height,
        "accepted": len(accepted),
        "rejected": rejected,
        "findings": [asdict(f) for f in findings],
    }
    atomic(
        root / "silver" / "quality" / dataset / f"{digest}.json",
        json.dumps(diagnostic, default=str, indent=2).encode(),
    )
    if rejected or any(f.severity == "error" for f in findings):
        atomic(root / "quarantine" / dataset / f"{digest}.bin", payload)
        raise ValueError("Ingestion rejected. Inspect silver/quality and quarantine.")
    if not accepted:
        raise ValueError("No quotes in source file")
    target = root / "silver" / dataset / f"partition={digest}" / "data.parquet"
    if not target.exists():
        publish(
            root,
            "silver",
            dataset,
            digest,
            quote_frame(accepted).with_columns(pl.lit(digest).alias("source_sha256")),
        )
    return len(accepted)


def load_quotes(root: Path, dataset: str) -> list[Quote]:
    path = root / "silver" / dataset
    files = sorted(path.glob("partition=*/data.parquet"))
    if not files:
        raise ValueError(f"No {dataset} partitions at {path}")
    rows: dict[tuple, Quote] = {}
    for file in files:
        for record in pl.read_parquet(file, hive_partitioning=False).iter_rows(named=True):
            quote = quote_from_row(record)
            key = quote.contract.exchange, quote.contract.symbol, quote.session, quote.available_at
            previous = rows.get(key)
            if previous is not None:
                old = asdict(previous)
                new = asdict(quote)
                old.pop("ingested_at")
                new.pop("ingested_at")
                if old != new:
                    raise ValueError(f"Conflicting quote vintages across source files: {key}")
                if previous.ingested_at <= quote.ingested_at:
                    continue
            rows[key] = quote
    return list(rows.values())


def observation_frame(rows: list[dict[str, Any]], retrieved: datetime, digest: str) -> pl.DataFrame:
    return pl.DataFrame(rows).with_columns(
        pl.lit(None, dtype=pl.Datetime("us", "UTC")).alias("available_at"),
        pl.lit(retrieved).alias("ingested_at"),
        pl.lit(digest).alias("vintage"),
    )


def publish_observations(
    root: Path,
    source: str,
    payload: bytes,
    rows: list[dict[str, Any]],
    retrieved: datetime,
    source_url: str | None = None,
) -> int:
    if not rows:
        raise ValueError(f"No usable observations for {source}")
    digest = snapshot(root, source, payload, retrieved, source_url)
    manifest = json.loads((root / "bronze" / source / digest / "manifest.json").read_text())
    first_seen = utc(manifest["retrieved_at"])
    target = root / "silver" / source / f"partition={digest}" / "data.parquet"
    if not target.exists():
        publish(root, "silver", source, digest, observation_frame(rows, first_seen, digest))
    return len(rows)


def noaa_rows(payload: bytes, station: str) -> list[dict[str, Any]]:
    observations: dict[tuple[date, str], float] = {}
    for identifier, raw_day, element, raw, _, quality, *_ in csv.reader(
        StringIO(gzip.decompress(payload).decode("ascii"))
    ):
        if identifier == station and not quality and element in {"TMIN", "TMAX", "PRCP"}:
            session = datetime.strptime(raw_day, "%Y%m%d").date()
            value = int(raw) / 10
            if (session, element) in observations and observations[session, element] != value:
                raise ValueError(f"Conflicting NOAA values for {session} {element}")
            observations[session, element] = value
    dates = sorted({day for day, _ in observations})
    array = xr.DataArray(
        [
            [observations.get((day, element), float("nan")) for day in dates]
            for element in ("TMIN", "TMAX")
        ],
        dims=("element", "day"),
    )
    temperature = array.mean("element", skipna=False).values
    rows: list[dict[str, Any]] = []
    for day, mean in zip(dates, temperature, strict=True):
        # Conservative UTC bound after the local observation day has completed.
        event = datetime.combine(day, time(), timezone.utc)
        event = datetime.fromtimestamp(event.timestamp() + 2 * 86400, timezone.utc)
        features = {}
        if mean == mean and observations[day, "TMIN"] <= observations[day, "TMAX"]:
            features.update(
                {
                    "HDD18": (max(0.0, 18 - mean), "degC-day"),
                    "CDD18": (max(0.0, mean - 18), "degC-day"),
                }
            )
        precip = observations.get((day, "PRCP"))
        if precip is not None and precip >= 0:
            features["PRCP"] = precip, "mm"
        rows.extend(
            {
                "series": f"{station}:{name}",
                "event_at": event,
                "value": float(value),
                "unit": unit,
                "observation_date": day,
            }
            for name, (value, unit) in features.items()
        )
    return rows


def weather(root: Path, station: str, local: Path | None = None) -> int:
    if not re.fullmatch(r"[A-Z0-9]{11}", station):
        raise ValueError("Expected an 11-character GHCN-Daily station ID")
    if local is not None:
        payload = local.read_bytes()
    else:
        try:
            response = httpx.get(
                f"https://www.ncei.noaa.gov/pub/data/ghcn/daily/by_station/{station}.csv.gz",
                timeout=30,
                follow_redirects=True,
            )
            response.raise_for_status()
        except httpx.HTTPError as error:
            raise ValueError(f"NOAA request failed ({type(error).__name__})") from None
        payload = response.content
    return publish_observations(root, "weather", payload, noaa_rows(payload, station), now())


def fundamentals(root: Path, key: str, series: str, unit: str) -> int:
    if not re.fullmatch(r"[A-Z0-9._-]+", series):
        raise ValueError("Invalid EIA series ID")
    try:
        response = httpx.get(
            f"https://api.eia.gov/v2/seriesid/{series}",
            params={"api_key": key, "length": 5000},
            timeout=30,
        )
        response.raise_for_status()
    except httpx.HTTPError as error:
        raise ValueError(f"EIA request failed ({type(error).__name__})") from None
    body = response.json()["response"]
    if int(body["total"]) > len(body["data"]):
        raise ValueError("EIA response was truncated")
    rows = []
    for row in body["data"]:
        if row["value"] is None:
            continue
        observed_unit = row.get("units")
        if observed_unit and observed_unit.casefold() != unit.casefold():
            raise ValueError(f"Unexpected EIA unit: {observed_unit}")
        day = date.fromisoformat(row["period"])
        rows.append(
            {
                "series": series,
                "event_at": datetime.combine(day, time(), timezone.utc),
                "value": float(row["value"]),
                "unit": observed_unit or unit,
            }
        )
    return publish_observations(root, "fundamentals", response.content, rows, now())

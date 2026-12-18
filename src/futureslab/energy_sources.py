"""Public EIA histories and CPC regional weather snapshots."""

from datetime import date, datetime, time, timedelta, timezone
from html.parser import HTMLParser
import re
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import polars as pl

from .ingestion import publish_observations
from .storage import now

EIA = {
    "WCESTUS1": (
        "https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx?n=PET&s=WCESTUS1&f=W",
        "thousand barrels",
    ),
    "WCRFPUS2": (
        "https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx?n=PET&s=WCRFPUS2&f=W",
        "thousand barrels per day",
    ),
    "NW2_EPG0_SWO_R48_BCF": (
        "https://www.eia.gov/dnav/ng/hist/nw2_epg0_swo_r48_bcfw.htm",
        "billion cubic feet",
    ),
}
CPC = "https://ftp.cpc.ncep.noaa.gov/htdocs/degree_days/weighted/daily_data"
EASTERN = ZoneInfo("America/New_York")


def get_public(url: str) -> bytes:
    try:
        with httpx.Client(
            transport=httpx.HTTPTransport(retries=2), follow_redirects=True, timeout=30
        ) as client:
            response = client.get(url)
            response.raise_for_status()
            return response.content
    except httpx.HTTPError as error:
        raise ValueError(f"Download failed for {url}: {type(error).__name__}") from error


class WeeklyTable(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[tuple[str, str]]] = []
        self.cells: list[tuple[str, str]] = []
        self.kind = ""
        self.text = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "tr":
            self.cells = []
        if tag == "td":
            self.kind = dict(attrs).get("class") or ""
            self.text = ""

    def handle_data(self, data: str) -> None:
        if self.kind in {"B3", "B5", "B6"}:
            self.text += data

    def handle_endtag(self, tag: str) -> None:
        if tag == "td":
            if self.kind in {"B3", "B5", "B6"}:
                self.cells.append((self.kind, self.text.strip()))
            self.kind = ""
        if tag == "tr" and self.cells:
            self.rows.append(self.cells)
            self.cells = []


def eia_history(payload: bytes, series: str, unit: str) -> list[dict[str, Any]]:
    parser = WeeklyTable()
    parser.feed(payload.decode("utf-8-sig"))
    result: dict[date, float] = {}
    for cells in parser.rows:
        kind, month = cells[0]
        if kind != "B6" or not re.fullmatch(r"\d{4}-[A-Za-z]{3}", month):
            continue
        if len(cells) % 2 != 1:
            raise ValueError("EIA date/value schema changed")
        for (day_kind, label), (value_kind, value) in zip(cells[1::2], cells[2::2], strict=True):
            if (day_kind, value_kind) != ("B5", "B3"):
                raise ValueError("EIA date/value schema changed")
            if value in {"", "-", "--", "NA", "W"}:
                continue
            observed = datetime.strptime(f"{month[:4]}/{label}", "%Y/%m/%d").date()
            parsed = float(value.replace(",", ""))
            if observed in result and result[observed] != parsed:
                raise ValueError(f"Conflicting EIA values for {observed}")
            result[observed] = parsed
    if not result:
        raise ValueError("EIA weekly table has no usable rows")
    return [
        {
            "series": series,
            "event_at": datetime.combine(observed + timedelta(days=1), time(), EASTERN).astimezone(
                timezone.utc
            ),
            "value": value,
            "unit": unit,
        }
        for observed, value in sorted(result.items())
    ]


def eia_public(root: Path, series: str) -> int:
    url, unit = EIA[series]
    raw = get_public(url)
    return publish_observations(
        root, "fundamentals", raw, eia_history(raw, series, unit), now(), url
    )


def provenance(root: Path, dataset: str) -> list[dict]:
    import json

    rows = []
    for path in sorted((root / "bronze" / dataset).glob("*/manifest.json")):
        manifest = json.loads(path.read_text())
        pv = root / "silver" / dataset / f"partition={manifest['sha256']}" / "data.parquet"
        if pv.is_file():
            frame = pl.read_parquet(pv, hive_partitioning=False)
            rows.append(
                manifest
                | {
                    "rows": frame.height,
                    "series": sorted(frame["series"].unique().to_list()),
                    "min_event": frame["event_at"].min(),
                    "max_event": frame["event_at"].max(),
                }
            )
    return rows


CPC_PRODUCTS = {
    "UtilityGas.Heating": ("utility_gas", "HDD"),
    "Population.Heating": ("population", "HDD"),
    "Population.Cooling": ("population", "CDD"),
}
CPC_REGIONS = dict(
    zip(
        ("1", "2", "3", "4", "5", "6", "7", "8", "9", "CONUS"),
        (
            "NEW_ENGLAND",
            "MIDDLE_ATLANTIC",
            "EAST_NORTH_CENTRAL",
            "WEST_NORTH_CENTRAL",
            "SOUTH_ATLANTIC",
            "EAST_SOUTH_CENTRAL",
            "WEST_SOUTH_CENTRAL",
            "MOUNTAIN",
            "PACIFIC",
            "CONUS",
        ),
        strict=True,
    )
)


def cpc_daily(payload: bytes, product: str, year: int) -> list[dict[str, Any]]:
    import csv

    weights, feature = CPC_PRODUCTS[product]
    meta = payload.decode("utf-8-sig").splitlines()
    expected = "Heating" if feature == "HDD" else "Cooling"
    expected_weights = "Utility Gas" if weights == "utility_gas" else "Population"
    if meta[:3] != [
        f"Product: Daily {expected} Degree Days",
        "Regions: CPC::Regions::CensusDivisions",
        f"Weights: {expected_weights}",
    ]:
        raise ValueError("Unexpected CPC product metadata")
    header, *body = csv.reader(meta[3:], delimiter="|")
    if header[0] != "Region":
        raise ValueError("Missing CPC region column")
    days = [datetime.strptime(label, "%Y%m%d").date() for label in header[1:]]
    if any(day.year != year for day in days) or days != sorted(set(days)):
        raise ValueError("Unexpected CPC date range")
    rows = []
    seen = set()
    for code, *values in body:
        if code not in CPC_REGIONS or code in seen:
            raise ValueError(f"Unknown or duplicate CPC region {code}")
        seen.add(code)
        for day, value in zip(days, values, strict=True):
            if value.strip() in {"", "NA", "-999", "-9999"}:
                continue
            number = int(value)
            if number < 0:
                raise ValueError("Degree days cannot be negative")
            rows.append(
                {
                    "series": f"CPC:{CPC_REGIONS[code]}:{weights}:{feature}65",
                    "event_at": datetime.combine(day + timedelta(days=2), time(), timezone.utc),
                    "value": float(number),
                    "unit": "degF-day",
                }
            )
    if seen != set(CPC_REGIONS):
        raise ValueError("CPC census division set changed")
    return rows


def regional_weather(root: Path, year: int) -> int:
    if not 2001 <= year <= now().year:
        raise ValueError("Choose a CPC year from 2001 to the present")
    total = 0
    for product in CPC_PRODUCTS:
        url = f"{CPC}/{year}/{product}.txt"
        raw = get_public(url)
        total += publish_observations(
            root, "weather", raw, cpc_daily(raw, product, year), now(), url
        )
    return total


def gas_release(root: Path) -> int:
    import json

    url = "https://ir.eia.gov/ngs/wngsr.json"
    raw = get_public(url)
    release = json.loads(raw.decode("utf-8-sig"))
    report_day = datetime.strptime(release["release_date"], "%Y-%b-%d %H:%M:%S").date()
    current_week = release["current_week"]
    selected = next(
        row for row in release["series"] if row["series_id"] == "png.nw2_epg0_swo_r48_bcf.w"
    )
    if selected["units"] != "billion cubic feet":
        raise ValueError("Unexpected gas release unit")
    rows = []
    for label, amount in selected["data"]:
        event = date.fromisoformat(label)
        rows.append(
            {
                "series": "WNGSR:LOWER48:storage",
                "event_at": datetime.combine(event + timedelta(days=1), time(), EASTERN).astimezone(
                    timezone.utc
                ),
                "value": float(amount),
                "unit": selected["units"],
                "release_date": report_day,
                "current_period": label == current_week,
            }
        )
    return publish_observations(root, "eia_gas_release", raw, rows, now(), url)


WPSR_APRIL = (date(2020, 4, 15), date(2020, 4, 22), date(2020, 4, 29))


def archived_crude_rows(payload: bytes, release: date) -> list[dict[str, Any]]:
    import csv
    from io import StringIO

    headings, *rows = csv.reader(StringIO(payload.decode("utf-8-sig")))
    if headings[0] != "STUB_1" or headings[3] != "Difference":
        raise ValueError("Unexpected archived WPSR data layout")
    (stocks,) = [row for row in rows if row and row[0] == "Commercial (Excluding SPR)"]
    result = []
    for label, amount in zip(headings[1:3], stocks[1:3], strict=True):
        observed = datetime.strptime(label, "%m/%d/%y").date()
        if not observed < release or (release - observed).days > 14:
            raise ValueError("Archived WPSR observation outside the release window")
        result.append(
            {
                "series": "WPSR:commercial_crude",
                "event_at": datetime.combine(
                    observed + timedelta(days=1), time(), EASTERN
                ).astimezone(timezone.utc),
                "value": float(amount.replace(",", "")) * 1000,
                "unit": "thousand barrels",
                "observation_date": str(observed),
                "release_date": str(release),
            }
        )
    return result


def wpsr_archive(root: Path) -> int:
    total = 0
    for release in WPSR_APRIL:
        label = release.strftime("%Y_%m_%d")
        url = f"https://www.eia.gov/petroleum/supply/weekly/archive/2020/{label}/csv/table4.csv"
        raw = get_public(url)
        total += publish_observations(
            root, "eia_wpsr_archive", raw, archived_crude_rows(raw, release), now(), url
        )
    return total


def main() -> None:
    import argparse
    import json

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data/energy"))
    parser.add_argument("--weather-year", type=int, default=2020)
    args = parser.parse_args()
    for series in EIA:
        print(f"{series}: {eia_public(args.data_dir, series)}")
    print(f"WNGSR report: {gas_release(args.data_dir)}")
    print(f"WPSR archive: {wpsr_archive(args.data_dir)} vintage rows")
    print(f"CPC regional: {regional_weather(args.data_dir, args.weather_year)}")
    manifests = {
        name: provenance(args.data_dir, name)
        for name in ("fundamentals", "weather", "eia_gas_release", "eia_wpsr_archive")
    }
    (args.data_dir / "sources.json").write_text(json.dumps(manifests, default=str, indent=2) + "\n")


if __name__ == "__main__":
    main()

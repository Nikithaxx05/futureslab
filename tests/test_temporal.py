from datetime import datetime, timedelta, timezone

import polars as pl
import pytest

from futureslab.research import leakage
from futureslab.storage import as_of, publish, snapshot, utc


def test_vintage_and_same_settlement(tmp_path):
    result = leakage(tmp_path)
    assert result["point_in_time"] == [None, 10.0, -8.0]
    assert result["changed_decisions"] == 2


def test_system_availability_and_future_append(tmp_path):
    event = datetime(2023, 1, 1, tzinfo=timezone.utc)
    available = event + timedelta(days=1)
    ingested = event + timedelta(days=2)
    rows = pl.DataFrame(
        {
            "series": ["inventory"],
            "event_at": [event],
            "available_at": [available],
            "ingested_at": [ingested],
            "vintage": ["first"],
            "value": [10.0],
            "unit": ["bbl"],
        }
    )
    path = publish(tmp_path, "silver", "inventory", "batch", rows)
    assert len(as_of(path, available)) == 1
    assert as_of(path, available, "system") == []
    earlier = as_of(path, ingested, "system")
    assert len(earlier) == 1
    future = rows.with_columns(pl.lit(ingested + timedelta(days=1)).alias("event_at"))
    publish(tmp_path, "silver", "inventory", "batch", pl.concat([rows, future]))
    assert as_of(path, ingested, "system") == earlier


def test_snapshot_idempotent(tmp_path):
    retrieved = datetime(2023, 1, 1, tzinfo=timezone.utc)
    key = snapshot(tmp_path, "test", b"fixed", retrieved)
    manifest = tmp_path / "bronze" / "test" / key / "manifest.json"
    original = manifest.read_bytes()
    assert snapshot(tmp_path, "test", b"fixed", retrieved + timedelta(days=1)) == key
    assert original == manifest.read_bytes()


def test_naive_timestamp_rejected():
    with pytest.raises(ValueError, match="timezone"):
        utc("2023-01-01T10:00:00")


def test_feature_join_preserves_repeated_and_unmatched_decisions(tmp_path):
    from futureslab.features import join_latest

    leakage(tmp_path)
    event = utc("2023-01-03T15:00:00+00:00")
    decisions = pl.DataFrame(
        {"decision": [event + timedelta(hours=4), event, event + timedelta(hours=4)]}
    )
    path = tmp_path / "silver/synthetic_fundamentals/partition=*/data.parquet"
    joined = join_latest(decisions, path, ["synthetic_inventory", "unknown"], "market")
    assert joined["decision"].to_list() == decisions["decision"].to_list()
    assert joined["synthetic_inventory"].to_list() == [10.0, None, 10.0]
    assert joined["unknown"].null_count() == 3

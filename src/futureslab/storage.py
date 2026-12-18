"""Content-addressed snapshots and bitemporal observation queries."""

from datetime import datetime, timezone
from hashlib import file_digest, sha256
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

import duckdb
import polars as pl


def utc(value: str | datetime) -> datetime:
    parsed = datetime.fromisoformat(value) if isinstance(value, str) else value
    if parsed.utcoffset() is None:
        raise ValueError("A timezone offset is required")
    return parsed.astimezone(timezone.utc)


def now() -> datetime:
    return datetime.now(timezone.utc)


def atomic(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        try:
            handle.write(payload)
            handle.close()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def snapshot(
    root: Path, source: str, payload: bytes, retrieved: datetime, source_url: str | None = None
) -> str:
    digest = sha256(payload).hexdigest()
    directory = root / "bronze" / source / digest
    target_payload = directory / "payload"
    if target_payload.exists():
        verify_snapshot(target_payload, digest)
    else:
        atomic(target_payload, payload)
    manifest = {
        "source": source,
        "sha256": digest,
        "run_id": digest,
        "version": 1,
        "retrieved_at": retrieved.isoformat(),
    }
    if source_url is not None:
        manifest["source_url"] = source_url
    directory.mkdir(parents=True, exist_ok=True)
    # Exclusive publication preserves the first retrieval on identical reruns.
    with NamedTemporaryFile(dir=directory) as handle:
        handle.write(json.dumps(manifest, indent=2).encode())
        handle.flush()
        target = directory / "manifest.json"
        try:
            target.hardlink_to(Path(handle.name))
        except FileExistsError:
            pass
    return digest


def verify_snapshot(path: Path, expected: str) -> None:
    with path.open("rb") as handle:
        digest = file_digest(handle, "sha256").hexdigest()
    if digest != expected:
        raise ValueError(f"Bronze checksum mismatch: {path}")


def publish(root: Path, layer: str, dataset: str, partition: str, frame: pl.DataFrame) -> Path:
    path = root / layer / dataset / f"partition={partition}" / "data.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        try:
            frame.write_parquet(temp)
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)
    return path


def as_of(path: Path, decision: datetime, mode: str = "market") -> list[tuple]:
    """Return one value per series and event, ranked by eligible vintage."""
    predicates = {
        "market": "available_at <= $2",
        "system": "ingested_at <= $2 AND (available_at IS NULL OR available_at <= $2)",
    }
    predicate = predicates[mode]
    with duckdb.connect() as db:
        return db.execute(
            f"""
            SELECT series, event_at, value, unit, available_at, ingested_at, vintage
            FROM read_parquet($1, hive_partitioning=false)
            WHERE event_at <= $2 AND {predicate}
            QUALIFY row_number() OVER (
                PARTITION BY series, event_at
                ORDER BY coalesce(available_at, ingested_at) DESC, ingested_at DESC, vintage DESC
            ) = 1
            ORDER BY series, event_at
            """,
            [str(path), utc(decision)],
        ).fetchall()

import gzip
import json

import httpx
import pytest

from futureslab.ingestion import import_quotes, load_quotes, quote_frame, weather
from futureslab.research import demo, fixtures
from futureslab.storage import as_of, now


def test_idempotent_import(tmp_path):
    source = tmp_path / "contracts.parquet"
    quote_frame(fixtures(2, 1)).write_parquet(source)
    count = import_quotes(tmp_path, source)
    assert import_quotes(tmp_path, source) == count
    assert len(load_quotes(tmp_path, "futures")) == count
    assert len(list(tmp_path.glob("silver/futures/partition=*/data.parquet"))) == 1


def test_bad_row_quarantined(tmp_path):
    source = tmp_path / "contracts.csv"
    source.write_text("root,volume\nCL,500\n")
    with pytest.raises(ValueError, match="rejected"):
        import_quotes(tmp_path, source)
    assert not list(tmp_path.glob("silver/futures/partition=*"))
    quality = next(tmp_path.glob("silver/quality/futures/*.json"))
    assert json.loads(quality.read_text())["rejected"][0]["rule"] == "schema"


def test_noaa_mock_and_revision_safety(tmp_path, monkeypatch):
    payload = gzip.compress(
        b"USW00094728,20230101,TMIN,0,,,,\n"
        b"USW00094728,20230101,TMAX,200,,,,\n"
        b"USW00094728,20230101,PRCP,40,,X,,\n"
    )
    monkeypatch.setattr(
        httpx,
        "get",
        lambda *a, **k: httpx.Response(
            200, content=payload, request=httpx.Request("GET", "https://example.test")
        ),
    )
    assert weather(tmp_path, "USW00094728") == 2
    path = next(tmp_path.glob("silver/weather/partition=*/data.parquet"))
    assert as_of(path, now()) == []
    assert [row[2] for row in as_of(path, now(), "system")] == [0.0, 8.0]


def test_demo(tmp_path):
    result = demo(tmp_path)
    assert result["data"] == "synthetic"
    assert result["markets"] == 2
    assert result["leakage"]["changed_decisions"] == 2
    assert len(list(tmp_path.glob("figures/*.png"))) == 6
    assert list(tmp_path.glob("gold/transactions/partition=*/data.parquet"))


def test_eia_mock_keeps_snapshot_out_of_market_history(tmp_path, monkeypatch):
    from futureslab.ingestion import fundamentals

    def fake_get(url, *, params, timeout):
        assert url.endswith("/PET.WCESTUS1.W")
        assert params["api_key"] == "test-key"
        return httpx.Response(
            200,
            json={
                "response": {
                    "total": "1",
                    "data": [{"period": "2023-02-03", "value": "725", "units": "Thousand Barrels"}],
                }
            },
            request=httpx.Request("GET", "https://example.test"),
        )

    monkeypatch.setattr(httpx, "get", fake_get)
    assert fundamentals(tmp_path, "test-key", "PET.WCESTUS1.W", "Thousand Barrels") == 1
    path = next(tmp_path.glob("silver/fundamentals/partition=*/data.parquet"))
    assert as_of(path, now()) == []
    assert as_of(path, now(), "system")[0][2] == 725


def test_cli_import_validate_and_backtest(tmp_path, monkeypatch, capsys):
    import sys

    from futureslab.cli import main

    source = tmp_path / "quotes.parquet"
    quote_frame(fixtures(3, 1)).write_parquet(source)

    def cli(*args):
        monkeypatch.setattr(sys, "argv", ["futureslab", "--data-dir", str(tmp_path), *args])
        main()
        return capsys.readouterr().out

    assert "futures observations" in cli("ingest", "--source", "futures", "--file", str(source))
    assert json.loads(cli("validate", "--market", "SIM:SIM0"))["quotes"] > 0
    assert json.loads(cli("backtest", "--strategy", "momentum"))["('SIM', 'SIM0')"]["sessions"] > 0

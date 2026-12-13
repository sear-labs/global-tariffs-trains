"""The SDMX parser, on a real WITS response cut to three products. No network."""
import json
from pathlib import Path

import build_tables as bt
import pandas as pd
import pytest

FIXTURE = Path(__file__).parent / "fixtures" / "afg_000_2008_head.json"


def test_parse_reads_each_product_with_its_own_code_and_rate():
    rows = bt.parse(json.loads(FIXTURE.read_text(encoding="utf-8")))
    assert [r["hs6"] for r in rows] == ["010110", "010190", "010210"]
    assert all(r["rate_pct"] == 2.5 and r["nomenclature"] == "H3" and r["n_lines"] == 1 for r in rows)


def test_downloaded_tables_are_internally_consistent():
    path = bt.OUT / "tariffs_mfn.parquet"
    if not path.exists():
        pytest.skip("no download built yet: run scripts/fetch_trains.py and scripts/build_tables.py")
    mfn = pd.read_parquet(path)
    # Six characters, digits almost always: WITS passes through a reporter's own national code
    # now and then (the Bahamas, 2022: "981A00", one row of 20 million), kept as sent.
    assert mfn["hs6"].str.fullmatch(r"[0-9A-Z]{6}").all()
    assert (~mfn["hs6"].str.fullmatch(r"\d{6}")).sum() < 10
    rated = mfn.dropna(subset=["rate_pct", "min_pct", "max_pct"])
    # WITS stores rates in single precision (3.699997 for 3.7): 6,095 averages sit up to 6e-5
    # points outside their own min or max. Anything past 1e-4 would be a real inconsistency.
    assert (rated["min_pct"] <= rated["rate_pct"] + 1e-4).all() and (rated["rate_pct"] <= rated["max_pct"] + 1e-4).all()
    assert not mfn.duplicated(["reporter", "partner", "year", "hs6"]).any()


def test_an_empty_rate_from_wits_reads_as_missing_not_as_an_error():
    # As WITS sends it where all lines under the code are specific duties: the rate slot is empty.
    doc = json.loads(FIXTURE.read_text(encoding="utf-8"))
    key, s = next(iter(doc["dataSets"][0]["series"].items()))
    obs_key = next(iter(s["observations"]))
    text = json.dumps(doc, separators=(",", ":"))
    good = json.dumps(s["observations"][obs_key], separators=(",", ":"))
    broken = "[," + good[1:].split(",", 1)[1]
    assert text.count(good) >= 1
    text = text.replace(good, broken, 1)
    with pytest.raises(json.JSONDecodeError):
        json.loads(text)
    rows = bt.parse(bt.loads(text))
    assert sum(r["rate_pct"] is None for r in rows) == 1
    assert len(rows) == len(bt.parse(doc))

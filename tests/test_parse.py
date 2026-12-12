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
    assert mfn["hs6"].str.fullmatch(r"\d{6}").all()
    rated = mfn.dropna(subset=["rate_pct", "min_pct", "max_pct"])
    assert (rated["min_pct"] <= rated["rate_pct"] + 1e-6).all() and (rated["rate_pct"] <= rated["max_pct"] + 1e-6).all()
    assert not mfn.duplicated(["reporter", "partner", "year", "hs6"]).any()

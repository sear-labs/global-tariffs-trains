"""Turn the stored TRAINS responses into tables, and report what the download covers.

    python scripts/build_tables.py

Reads data/raw/trains/{mfn,pref}/*.json.gz (scripts/fetch_trains.py) and writes:

    data/processed/tariffs_mfn.parquet    one row per reporter, year and HS6 code (partner 000)
    data/processed/tariffs_pref.parquet   one row per reporter, partner, year and HS6 code
    data/processed/coverage.csv           per reporter: years with MFN data, products, partners;
                                          committed, so what the data covers is on record
    data/MANIFEST.sha256                  every raw file and its hash; committed

Each row: the simple average of the reporter's ad valorem tariff lines under that HS6 code
(rate_pct), their min and max, how many lines there are, how many are not ad valorem (specific
duties, left out of the average), and the HS nomenclature the reporter used that year. HS
nomenclatures differ across years (HS2002 to HS2022), so the same six digits can mean different
products in different years: compare across years within one nomenclature, or concord first.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "trains"
OUT = ROOT / "data" / "processed"
MANIFEST = ROOT / "data" / "MANIFEST.sha256"


# WITS writes a missing rate as nothing at all ("observations":{"0":[,0,null,...]}), which is
# not JSON. It happens where every tariff line under the HS6 code is a specific duty, so there is
# no ad valorem average; 472 of the 1,471 preferential responses fetched 2026-12 have at least
# one. Only the first slot was ever seen empty, but any empty slot in an observation reads as null.
OBSERVATION = re.compile(r'("observations":\{"\d+":\[)([^\]]*)(\])')


def loads(text: str) -> dict:
    """Parse a WITS response, reading an empty observation value as null."""
    return json.loads(OBSERVATION.sub(
        lambda m: m.group(1) + ",".join(v or "null" for v in m.group(2).split(",")) + m.group(3),
        text))


def parse(doc: dict) -> list[dict]:
    """Rows from one SDMX-JSON response: one per HS6 code."""
    series_dims = doc["structure"]["dimensions"]["series"]
    products = next(d["values"] for d in series_dims if d["id"] == "PRODUCTCODE")
    series = doc["dataSets"][0]["series"]
    keys = [k.split(":") for k in series]
    # WITS's own keyPosition for the product does not match the keys it sends (it says 3; the
    # keys put it at 2). Find the slot from the data: the only one that varies across series.
    varying = [i for i in range(len(keys[0])) if len({k[i] for k in keys}) > 1]
    if len(products) > 1 and len(varying) != 1:
        raise ValueError(f"cannot tell which key slot is the product: {varying}")
    pos = varying[0] if varying else 0
    attrs = doc["structure"]["attributes"]["observation"]
    rows = []
    for key, s in series.items():
        obs = next(iter(s["observations"].values()))
        a = {attrs[i]["id"]: (attrs[i]["values"][j]["id"] if j is not None and attrs[i]["values"] else None)
             for i, j in enumerate(obs[1:])}
        rows.append({"hs6": products[int(key.split(":")[pos])]["id"],
                     "rate_pct": float(obs[0]) if obs[0] is not None else None,
                     "min_pct": float(a["MIN_RATE"]) if a.get("MIN_RATE") else None,
                     "max_pct": float(a["MAX_RATE"]) if a.get("MAX_RATE") else None,
                     "n_lines": int(a["TOTALNOOFLINES"]) if a.get("TOTALNOOFLINES") else None,
                     "n_non_ad_valorem": int(a["NBR_NA_LINES"]) if a.get("NBR_NA_LINES") else None,
                     "nomenclature": a.get("NOMENCODE")})
    return rows


def read(datatype: str) -> pd.DataFrame:
    frames = []
    for path in sorted((RAW / datatype).glob("*.json.gz")):
        reporter, partner, year = path.name.removesuffix(".json.gz").split("_")
        rows = parse(loads(gzip.decompress(path.read_bytes()).decode("utf-8")))
        if rows:
            f = pd.DataFrame(rows)
            f.insert(0, "year", int(year))
            f.insert(0, "partner", partner)
            f.insert(0, "reporter", reporter)
            frames.append(f)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def names() -> dict[str, str]:
    import fetch_trains
    return {a["reporter"]: a["name"] for a in fetch_trains.availability()}


def coverage(mfn: pd.DataFrame, pref: pd.DataFrame) -> pd.DataFrame:
    n = names()
    g = mfn.groupby("reporter")
    cov = pd.DataFrame({"years_with_mfn": g["year"].nunique(), "first_year": g["year"].min(),
                        "last_year": g["year"].max(),
                        "hs6_codes_last_year": mfn[mfn["year"] == mfn.groupby("reporter")["year"].transform("max")]
                        .groupby("reporter")["hs6"].nunique()})
    if not pref.empty:
        cov["pref_partners"] = pref.groupby("reporter")["partner"].nunique()
    cov.insert(0, "name", [n.get(r, "") for r in cov.index])
    return cov.reset_index()


def manifest() -> None:
    lines = [f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(ROOT / 'data').as_posix()}"
             for p in sorted((ROOT / "data" / "raw").rglob("*")) if p.is_file()]
    MANIFEST.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    mfn, pref = read("mfn"), read("pref")
    mfn.to_parquet(OUT / "tariffs_mfn.parquet", index=False)
    if not pref.empty:
        pref.to_parquet(OUT / "tariffs_pref.parquet", index=False)
    cov = coverage(mfn, pref)
    cov.to_csv(OUT / "coverage.csv", index=False)
    manifest()
    print(f"MFN: {len(mfn):,} rows, {mfn['reporter'].nunique()} reporters, years {mfn['year'].min()}-{mfn['year'].max()}")
    print(f"preferential: {len(pref):,} rows")

"""Download applied tariffs for every reporting country from UNCTAD TRAINS, through the WITS API.

    python scripts/fetch_trains.py plan              # write the list of calls to make
    python scripts/fetch_trains.py mfn  [--workers 4]   # MFN, every product, every reporter-year
    python scripts/fetch_trains.py pref [--workers 4]   # preferential, by partner, latest year per reporter
    python scripts/fetch_trains.py status            # how far each phase has got

The WITS API (https://wits.worldbank.org/witsapiintro.aspx) needs no key. One call returns one
reporter, one partner and one year, for every HS6 product at once (`product/all`), as SDMX-JSON:
per HS6 code the simple average of the reporter's national tariff lines under it, with their min,
max and count. Partner 000 is the MFN rate (what a country with no agreement pays). A preferential
rate is asked for with a partner code from that reporter-year's partner list: a country (156 is
China) or an agreement group (codes like C27 or N87).

Each answer is stored gzipped as received, data/raw/trains/<datatype>/<reporter>_<partner>_<year>.json.gz,
and a call is never made twice. "No records" (HTTP 404) is stored too, as a .none file, because it
is an answer. Anything else (timeouts, 5xx, 429) is not stored, so a re-run retries it. Run it
again after an interruption and it carries on where it stopped.

Which calls to make comes from WITS's data-availability list (every reporter-year TRAINS holds,
with its partner list), saved as data/raw/trains/availability.xml. That list stops at 2021, while
TRAINS itself has later years (Australia 2023 answers), so for every reporter the years after its
last listed one, up to PROBE_TO, are asked for as well.
"""
from __future__ import annotations

import argparse
import gzip
import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "trains"
AVAIL = RAW / "availability.xml"
PLAN = RAW / "plan.json"
AVAIL_URL = "https://wits.worldbank.org/API/V1/wits/datasource/trn/dataavailability/"
URL = ("https://wits.worldbank.org/API/V1/SDMX/V21/datasource/TRN/reporter/{r}/partner/{p}/"
       "product/all/year/{y}/datatype/reported?format=JSON")
PROBE_TO = 2025
TIMEOUT_S = 300
PAUSE_S = 1.0  # per worker, between calls: a free service

_print = threading.Lock()


def log(msg: str) -> None:
    with _print:
        print(time.strftime("%Y-%m-%d %H:%M:%S"), msg, flush=True)


def availability() -> list[dict]:
    """Every reporter-year in the availability list, with its partner codes."""
    if not AVAIL.exists():
        RAW.mkdir(parents=True, exist_ok=True)
        r = requests.get(AVAIL_URL, timeout=TIMEOUT_S)
        r.raise_for_status()
        AVAIL.write_bytes(r.content)
    return parse_availability(AVAIL.read_text(encoding="utf-8-sig"))


def parse_availability(text: str) -> list[dict]:
    pattern = (r'<wits:reporter countrycode="(\w+)" iso3Code="(\w*)" isgroup="(\w+)".*?<wits:name>(.*?)</wits:name>'
               r".*?<wits:year>(\d+)</wits:year>.*?<wits:partnerlist>(.*?)</wits:partnerlist>")
    return [{"reporter": c, "iso3": i, "is_group": g == "Yes", "name": n, "year": int(y),
             "partners": [p for p in pl.split(";") if p]}
            for c, i, g, n, y, pl in re.findall(pattern, text, re.DOTALL)]


def make_plan() -> dict:
    av = [a for a in availability() if not a["is_group"]]
    mfn = {(a["reporter"], a["year"]) for a in av}
    last = {}
    for a in av:
        last[a["reporter"]] = max(last.get(a["reporter"], 0), a["year"])
    probes = {(r, y) for r, y0 in last.items() for y in range(y0 + 1, PROBE_TO + 1)}
    latest = {a["reporter"]: a for a in av if a["year"] == last[a["reporter"]]}
    pref = sorted({(r, p, a["year"]) for r, a in latest.items() for p in a["partners"] if p != "000"})
    plan = {"mfn": sorted(mfn | probes), "pref": pref,
            "note": "mfn: (reporter, year), partner 000; pref: (reporter, partner, year) for each "
                    "reporter's latest listed year"}
    PLAN.write_text(json.dumps(plan, indent=0), encoding="utf-8")
    return plan


def path_for(datatype: str, r: str, p: str, y: int) -> Path:
    return RAW / datatype / f"{r}_{p}_{y}.json.gz"


def done(path: Path) -> bool:
    return path.exists() or path.with_suffix("").with_suffix(".none").exists()


def fetch_one(datatype: str, r: str, p: str, y: int) -> str:
    path = path_for(datatype, r, p, y)
    if done(path):
        return "cached"
    for attempt in range(5):
        try:
            resp = requests.get(URL.format(r=r, p=p, y=y), timeout=TIMEOUT_S)
        except requests.RequestException as e:
            wait = 30 * (attempt + 1)
            log(f"retry {r} {p} {y} in {wait}s: {type(e).__name__}")
            time.sleep(wait)
            continue
        if resp.status_code == 200:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_bytes(gzip.compress(resp.content))
            tmp.replace(path)  # a half-written file never looks finished
            time.sleep(PAUSE_S)
            return "ok"
        if resp.status_code == 404:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.with_suffix("").with_suffix(".none").write_text(resp.text[:200], encoding="utf-8")
            time.sleep(PAUSE_S)
            return "none"
        wait = int(resp.headers.get("Retry-After", 60 * (attempt + 1)))
        log(f"HTTP {resp.status_code} for {r} {p} {y}; retry in {wait}s")
        time.sleep(wait)
    return "failed"


def run(datatype: str, calls: list[tuple[str, str, int]], workers: int) -> None:
    todo = [c for c in calls if not done(path_for(datatype, *c))]
    log(f"{datatype}: {len(calls)} calls, {len(calls) - len(todo)} already done, {len(todo)} to go")
    counts: dict[str, int] = {}
    with ThreadPoolExecutor(workers) as pool:
        futures = {pool.submit(fetch_one, datatype, *c): c for c in todo}
        for i, f in enumerate(as_completed(futures), 1):
            outcome = f.result()
            counts[outcome] = counts.get(outcome, 0) + 1
            if i % 50 == 0 or i == len(todo):
                log(f"{datatype}: {i}/{len(todo)} {counts}")
    log(f"{datatype}: finished {counts}")


def status() -> None:
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    for datatype, calls in [("mfn", [(r, "000", y) for r, y in plan["mfn"]]),
                            ("pref", [tuple(c) for c in plan["pref"]])]:
        got = sum(path_for(datatype, *c).exists() for c in calls)
        none = sum(path_for(datatype, *c).with_suffix("").with_suffix(".none").exists() for c in calls)
        print(f"{datatype}: {got} with data, {none} no records, {len(calls) - got - none} to go, of {len(calls)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", choices=["plan", "mfn", "pref", "status"])
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    if args.phase == "plan":
        p = make_plan()
        print(f"mfn calls: {len(p['mfn'])}; pref calls: {len(p['pref'])}")
    elif args.phase == "status":
        status()
    else:
        plan = json.loads(PLAN.read_text(encoding="utf-8")) if PLAN.exists() else make_plan()
        calls = ([(r, "000", y) for r, y in plan["mfn"]] if args.phase == "mfn"
                 else [tuple(c) for c in plan["pref"]])
        run(args.phase, calls, args.workers)

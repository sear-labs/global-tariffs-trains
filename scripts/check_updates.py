"""Ask WITS whether TRAINS has new tariff data, and download only what is new.

    python scripts/check_updates.py            # what the monthly scheduled task runs
    python scripts/check_updates.py --dry-run  # compare the availability list only; download nothing

Two questions, because WITS's own list lags its data (it stops at 2021; the data reach 2023):

1. Has the availability list changed? If so the old list is kept under the date it was replaced,
   the plan is remade, and the calls it adds are made (MFN and preferential).
2. Has a reporter a recent year it did not have? Every reporter is asked for the current year and
   the three before it, except years already on disk. fetch_trains.py keeps "no records" as an
   answer and never asks again; here those answers are asked again, and replaced only by data.

A timeout or server error is "no answer", never "no data": it is counted, and asked next month.
Progress and results go to updates.log. New data is not built into the tables here: run
scripts/build_tables.py and open a pull request.
"""
from __future__ import annotations

import argparse
import datetime as dt
import gzip
import time
from concurrent.futures import ThreadPoolExecutor

import fetch_trains as ft
import requests

LOG = ft.ROOT / "updates.log"
YEARS_BACK = 3
TIMEOUT_S = 120
WORKERS = 4


def log(msg: str) -> None:
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:  # the scheduled task has no console
        f.write(line + "\n")


def compare(old: list[dict], new: list[dict]) -> list[tuple[str, int]]:
    """Reporter-years in the new list that are absent from the old one or have more partners."""
    before = {(a["reporter"], a["year"]): set(a["partners"]) for a in old if not a["is_group"]}
    return sorted((a["reporter"], a["year"]) for a in new if not a["is_group"]
                  and set(a["partners"]) - before.get((a["reporter"], a["year"]), set()))


def recent_calls(reporters: set[str], this_year: int) -> list[tuple[str, int]]:
    """The recent reporter-years with no data on disk, whether or not "no records" was the answer."""
    return [(r, y) for r in sorted(reporters) for y in range(this_year - YEARS_BACK, this_year + 1)
            if not ft.path_for("mfn", r, "000", y).exists()]


def ask(call: tuple[str, int]) -> str:
    """"new", "none" or "no answer". Two tries, so one slow reply does not hide a new year."""
    r, y = call
    for _ in range(2):
        try:
            resp = requests.get(ft.URL.format(r=r, p="000", y=y), timeout=TIMEOUT_S)
        except requests.RequestException:
            time.sleep(10)
            continue
        time.sleep(ft.PAUSE_S)
        if resp.status_code == 404:
            return "none"
        if resp.status_code == 200:
            path = ft.path_for("mfn", r, "000", y)
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_bytes(gzip.compress(resp.content))
            tmp.replace(path)
            path.with_suffix("").with_suffix(".none").unlink(missing_ok=True)
            return "new"
        time.sleep(10)
    return "no answer"


def update_list(today: dt.date, dry_run: bool) -> list[tuple[str, int]] | None:
    """Reporter-years the availability list has gained; None if WITS did not answer."""
    old_bytes, old = ft.AVAIL.read_bytes(), ft.availability()
    try:
        r = requests.get(ft.AVAIL_URL, timeout=ft.TIMEOUT_S)
        r.raise_for_status()
    except requests.RequestException as e:
        log(f"availability list: no answer ({type(e).__name__})")
        return None
    if r.content == old_bytes:
        log("availability list: unchanged")
        return []
    new = ft.parse_availability(r.content.decode("utf-8-sig"))
    if len(new) < 0.9 * len(old):  # an error page or half a list must not replace a good one
        log(f"availability list: only {len(new)} entries against {len(old)}; ignored")
        return None
    gained = compare(old, new)
    log(f"availability list: changed, {len(gained)} reporter-years new or with new partners: {gained[:20]}")
    if not dry_run:
        ft.AVAIL.with_name(f"availability_until_{today}.xml").write_bytes(old_bytes)
        ft.AVAIL.write_bytes(r.content)
        plan = ft.make_plan()
        ft.run("mfn", [(r, "000", y) for r, y in plan["mfn"]], WORKERS)
        ft.run("pref", [tuple(c) for c in plan["pref"]], WORKERS)
    return gained


def main(dry_run: bool = False) -> None:
    today = dt.date.today()
    log("check started")
    gained = update_list(today, dry_run)
    if dry_run:
        return
    calls = recent_calls({a["reporter"] for a in ft.availability() if not a["is_group"]}, today.year)
    with ThreadPoolExecutor(WORKERS) as pool:
        answers = dict(zip(calls, pool.map(ask, calls)))
    new = [c for c, a in answers.items() if a == "new"]
    silent = [c for c, a in answers.items() if a == "no answer"]
    log(f"recent years: asked {len(calls)}, new {len(new)} {new[:20]}, no answer {len(silent)} {silent[:20]}")
    if new or gained:
        log("NEW DATA: run scripts/build_tables.py and open a pull request")
    elif silent or gained is None:
        log("nothing new found, but some questions got no answer")
    else:
        log("nothing new")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    try:
        main(ap.parse_args().dry_run)
    except Exception as e:
        log(f"FAILED: {type(e).__name__}: {e}")
        raise

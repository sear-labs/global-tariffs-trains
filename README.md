# global-tariffs-trains

Applied import tariffs for every country that reports them, from UNCTAD TRAINS through the World
Bank's WITS API: MFN rates for every HS6 product and every year TRAINS holds, and preferential
(trade-agreement) rates by partner for each country's latest year.

| | |
|---|---|
| **Owner** | Dr. Erick C. Jones Jr., SEAR Lab, University of Texas at Arlington |
| **Standard** | https://github.com/sear-labs/code-standard - read it first and last |
| **Started** | 2026-12-12, from the tariff work in `sear-labs/lab-ai-opt-model` |

## Getting the data

    python -m venv .venv && .venv/Scripts/pip install -e ".[dev]"
    python scripts/fetch_trains.py plan     # the calls to make, from WITS's availability list
    python scripts/fetch_trains.py mfn      # about 4,500 calls; roughly 12 hours at 4 workers
    python scripts/fetch_trains.py pref     # about 1,500 calls; roughly 4 hours
    python scripts/fetch_trains.py status
    python scripts/build_tables.py          # parquet tables, coverage.csv, the manifest

    python scripts/check_updates.py         # what TRAINS has added since; downloads only that

The last one runs once a month on the lab machine (Windows Task Scheduler, "global-tariffs-trains
monthly check") and writes to `updates.log`.

The WITS API needs no key. Every answer is kept, gzipped, as received; a re-run makes only the
calls that have no answer yet. See the docstrings at the top of each script for what each number
is and is not.

## What the numbers are not

- **Not the duty actually paid.** These are scheduled applied rates, simple averages over the
  national tariff lines under each HS6 code, not trade-weighted, and not net of quotas,
  exemptions or special regimes.
- **No specific (per-unit) duties in the average.** They are counted, not converted.
- **No trade remedies:** anti-dumping, countervailing and safeguard duties, and measures such as
  the US duties under sections 232 and 301, are not in TRAINS.
- **HS versions differ by year.** The same six digits can name different products under HS2017
  and HS2022; compare within one nomenclature or concord first.

## What lives where

Code, data and analysis are here: the data on disk, listed with hashes in `data/MANIFEST.sha256`,
which is committed once the download is complete and `scripts/build_tables.py` has run.
`DECISIONS.md` records design decisions; `CLAUDE_LOG.md` is the chats' work log. Notes, outlines,
briefs, presentations and drafts live in the lab Drive.

## Contributions

- **Jones**: Conceptualization (lead), Methodology (lead), Software (lead; directed AI-written
  code), Data curation (lead), Resources, Supervision.
- AI tools: Claude (Claude Code; Claude Opus 5.5) — wrote and tested the download and parsing
  code, ran the download, and wrote the documentation; directed and reviewed by Jones.


# Working rules for this repository

The rules are not in this file. They live in one document:

    https://github.com/sear-labs/code-standard

**Read it first and last.** First, because it decides how the work is done. Last, because
a change you are about to make may be something it already settles.

## Specific to this repo

The data is downloaded, not committed: `data/raw/` and `data/processed/` are ignored, and
`data/MANIFEST.sha256` lists every raw file with its hash (committed once the download is complete). `scripts/fetch_trains.py`
rebuilds the download and resumes where it stopped; `scripts/build_tables.py` rebuilds the tables.

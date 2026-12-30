# Claude log

## 2026-12-12 - started

Jones asked for applied tariffs for every country, "worth an analysis by itself", after learning
that `lab-ai-opt-model` holds only 663 MFN rates (39 importers, 17 products, 2023) for its quotes.
That repo asked the API for those 17 HS6 codes alone because the quotes needed nothing more; one
call can return every product (`product/all`) instead, which was never tested there.

Its note that the API does not return preferential rates for a named partner was wrong. A
partner-specific call answers when the partner is in that reporter-year's partner list
(Australia-China 2021 returned 450 KB); the 404 it was based on asked for a year (2023) whose list
the availability file does not have. Preferential calls here use only listed partners.

The availability list stops at 2021 (193 reporters), but TRAINS answers for later years
(Australia 2023), so the plan also asks each reporter for every year after its last listed one, to
2025: 4,511 MFN calls and 1,483 preferential ones. Download started 2026-12-12 11:24, four workers.

## 2026-12-13 - download finished, tables built

The download ended 2026-12-13 07:02, after 19.6 hours. MFN: 3,834 responses with data and 677
with none. Preferential: 1,471 and 12. That is 422 MB on disk, every file listed with its hash in
`data/MANIFEST.sha256`. The probes past the availability list found 2022 (141 reporters) and 2023
(144), and nothing at all for 2024 or 2025 (193 of 193 empty each).

`scripts/build_tables.py` first failed: 472 preferential responses are not JSON. WITS writes a
missing rate as an empty slot (`"observations":{"0":[,0,null,...]}`). Every one examined is an HS6
code whose tariff lines are all specific duties (e.g. Norway-578 2021, 020410: one line, one
non-ad-valorem), so there is no ad valorem average to give. `loads()` now reads an empty slot as
null; with it all 472 parse, and a test makes the same break in the fixture.

The tables: 19,953,432 MFN rows (193 reporters, 1988-2023) and 4,208,227 preferential rows (155
reporters, 293 partner codes, 1990-2021). The consistency test, skipped until now, ran on them and
found two things that are WITS's, not ours, so the test now allows them and says why: one product
code that is not six digits (the Bahamas 2022, `981A00`, a national code), and 6,095 averages lying
up to 6e-5 points outside their own min or max (single-precision storage: 3.699997 for 3.7).

## 2026-12-30 - a monthly check for new TRAINS data

Asked by Jones. `scripts/check_updates.py` re-fetches WITS's availability list and, because that list
lags the data, also asks every reporter for the current year and the three before it. The download
script keeps "no records" as a final answer, so on its own it would never have noticed 2024
arriving. A timeout counts as "no answer", not "no data". It downloads only what is new and says so
in `updates.log`; building the tables from it stays a deliberate step with a pull request.

Run by Windows Task Scheduler, "global-tariffs-trains monthly check", on the 5th of each month on
IE-132612, while Jones is signed in; a missed run starts at the next chance.

By hand the same day, before the script existed: the list was identical to 2026-12-12's, and there
was no 2024 data for the US, China, the EU, Japan, the UK or Australia.

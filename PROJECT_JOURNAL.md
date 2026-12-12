# Project journal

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

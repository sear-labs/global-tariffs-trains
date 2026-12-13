# Decisions

One line per decision: date — decision — why — who decided. Lines are never rewritten; a
reversal is a new line citing the date it changes (code standard, Part 2c).

2026-12-12 — Analyse applied tariffs for every reporting country, in a repository of its own — a worldwide tariff analysis is worth doing by itself, apart from the shipment-cost bot it grew out of — Jones
2026-12-12 — Download everything TRAINS holds: MFN rates for every HS6 product and reporter-year, and preferential rates by listed partner for each reporter's latest year, however long it takes — the analysis should start from what the data covers, not from a subset chosen in advance — Jones
2026-12-12 — Keep the downloaded data out of git, with a manifest of hashes committed once the download is complete and a script that rebuilds it — about 400 MB gzipped and rebuildable from a free API; raw data stays out unless small, public and immutable — Jones (the code standard's gitignore-starter)
2026-12-13 — Project type: PI-led; Jones first author — the PI's idea, carried through by the PI — Jones
2026-12-13 — Make the repository public — it holds code, a hash manifest and a coverage summary of public UNCTAD TRAINS data, and no data itself; the 20-hour download is easy to repeat with the script, while the analysis, which is the contribution, is not written here yet — Jones

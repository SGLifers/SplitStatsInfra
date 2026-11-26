# Tournament imports

Implement reviewed, repeatable event imports here. SplitStatsWeb retains the frontend and its approved static tournament assets. Start with its October 4, 2026 Super Sweats KOTH dataset at commit `79a643f04acb35518a485a7c959c3b8c0a53d2f2`.

The reviewed generated artifact contains six matches, with scoreboard rows only for matches 1, 2, 3 and 5. Preserve missing values, curated winner/team overrides and video references. The original builder depends on a workbook outside the frontend checkout; do not assume a clean checkout can regenerate it.

An import manifest should pin the source commit/hash, event ID, input formats, parser/import revision and reviewed name mappings. Parse the assignment-wrapped dataset as data rather than executing its JavaScript. Keep field-level log/CSV/curation provenance and treat medal events versus preaggregated medal rows as representations to reconcile, not additive inputs.

Use stable event-local match IDs and idempotency so rerunning an import does not add counts twice. Imported event totals remain separate from community totals unless an explicit deduplication policy enables a combined scope. Raw/private import data stays outside Git. Import code and manifests are not implemented yet.

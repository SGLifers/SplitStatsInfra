# Tournament imports

`import_tournament.py` converts the reviewed assignment-wrapped `SplitStatsWeb/data.js` artifact into version-one observations. It parses JSON without executing JavaScript and does not upload anything. The reviewed October 4, 2026 Super Sweats KOTH artifact contains six matches, with scoreboard rows only for matches 1, 2, 3 and 5. Medal events and player aggregates are alternative representations, never added together.

```sh
python imports/tournaments/import_tournament.py --data /path/to/SplitStatsWeb/data.js --event-id super-sweats-koth-2026-10-04 --title "Super Sweats KOTH" --date 2026-10-04T00:00:00Z --output artifacts/tournament-observations.json
```

Use `--aliases` for an explicitly reviewed exact name map, and increase `--revision` for corrected inputs. Stable event-local match identities and source hashes make reruns idempotent. Winner/team curation and videos remain event evidence; absent boards retain missing metrics. Approved outputs can later be submitted through the authenticated admin import route, separate from community totals. See [deployment instructions](../../docs/deployment.md).

The original frontend archive and its dataset remain intact. The historical builder depends on a workbook outside that checkout; this converter does not require or reconstruct that workbook. Keep private generated import files out of Git.

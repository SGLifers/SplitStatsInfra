# Unlinked community statistics

Community human participants no longer need a Discord registration to appear in totals, medals, rankings, player search or latest-ten player pages. Public projections mark provisional identities as Unlinked. The original observations and verified Discord alias rules are unchanged.

Only explicit human bot flags qualify for an unlinked profile. Known bots remain excluded; unknown bot identity stays private unless a reviewed alias establishes eligibility. Provisional IDs have their own namespace, and no Discord IDs or private game identifiers are exposed. Unambiguous names group by the existing NFC/casefold key. Duplicate names in one match get separate match-participant profiles, so neither row doubles the other's totals. Shared names across matches can still represent different people, which the dashboard explains.

Admin linking, effective intervals, per-match resolution, source corrections and bot reclassification all reuse the existing replacement contribution model. Linked history moves from provisional totals to reviewed profiles. Repeating a repair cannot add another match. The existing rebuild barrier preserves public snapshots while a multi-batch alias repair completes.

Deploy with the existing package/deployment scripts, preserving live configuration and budget pause. Reindex retained community matches using bounded `scripts/manage-seasons.py --limit 8` batches and `--after` cursors, previewing before `--apply`. This reads retained consolidated matches without resubmitting observations. Season ownership and latest-ten limits remain unchanged. No desktop update, new AWS resource or Discord permission is required.

# Multi-team Hotzone

The explicit log experience `MultiteamHotzone` maps to `multiteam_hotzone`, with a separate season leaderboard and recent-match feed. Regular `Hotzone` stays separate. The `MultiTeam_` world prefix is removed for display, so `/MAP_Fracture/MultiTeam_Fracture` displays as Fracture; raw evidence is retained.

On the verified P2P build, the automatic 2026-11-28 postgame capture provided three teams and 23 rows: 21 humans and two bots. Its labels were XP, Kills, Damage, Deaths and Captures. The native interpreter maps those exact labels, with Captures scoped to this mode. Zero is known, malformed values remain missing, and objective totals stay scoped to modes rather than combined across unrelated gamemodes. No new memory resolver or gameplay polling is needed.

The running Arena preview collected the complete game log and attached its automatic postgame scoreboard locally. Because its upload allowlist predated this mode, an operator queued that single validated attachment using the production C# wire projection and its original immutable observation/match identity. A SQLite backup was taken first. Original observations and local attachments were unchanged. This is a one-time pilot action, not an in-progress recovery or historical upload feature.

SGL's Hotzone preview enables subsequent automatic uploads. Switch desktop builds at a break before the next match starts. No collector reinstall or game restart is required for this classification change. The stable desktop release has not been published as part of this task.

Validation includes explicit experience separation, higher team indices, FFA/authority conflicts, bot exclusion, unlinked humans, zero/missing captures, out-of-order delivery and revision replacement without duplicate match totals. The backend suite has 112 passing tests; the dashboard has 23 passing tests and a successful frontend build. The portable collector checks and Windows desktop publish also passed.

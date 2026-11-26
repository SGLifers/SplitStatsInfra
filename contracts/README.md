# API contracts

[observation-v1.schema.json](observation-v1.schema.json) defines the versioned collector envelope; [API.md](API.md) defines intake, public reads, admin jobs and signed commands. Runtime validation additionally enforces cross-field identity, unique ordinals, bounded bodies, source restrictions and finite numbers. [Examples](examples/) include an observation emitted by SGL's synthetic C# parser.

SGL pins a schema copy and emits immutable observation bytes. Future scoreboard/memory observations reuse match and participant IDs and increase their source revision for corrections. They cannot overwrite log outcomes or medal events. Contradictory metrics remain unknown; mode disagreements are grouped as unknown.

SplitStatsWeb consumes public projections independently of desktop releases. Responses carry coverage and projection revision; leaderboard cursors are opaque and bound to filters/revision. Community histories contain only the latest ten entries. Discord IDs, raw archives and private source identifiers have no public lookup route. No generated client or cross-repository runtime dependency is required.

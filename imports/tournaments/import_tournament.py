"""Convert an approved assignment-wrapped static dataset to immutable observations.

No JavaScript is executed, no credentials are read and no network requests occur.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from splitstats.model import canonical, digest, validate


def convert(
    raw, event_id, title, date, aliases=None, source_revision=1, source_commit=None
):
    prefix = b"window.SPLITSTATS_DATA = "
    stripped = raw.strip()
    if not stripped.startswith(prefix) or not stripped.endswith(b";"):
        raise ValueError("Expected the approved data assignment.")
    data = json.loads(stripped[len(prefix) : -1])
    aliases = aliases or {}
    result = []
    event = {
        "id": event_id,
        "title": title,
        "date": date,
        "sourceHash": hashlib.sha256(raw).hexdigest(),
    }

    if source_commit:
        event["sourceCommit"] = source_commit

    def name(value):
        return aliases.get(value, value)

    for m in data["matches"]:
        number = m["Match"]
        rows = [r for r in data["players"] if r["Match"] == number]
        boards = [r for r in data.get("scoreboards", []) if r["Match"] == number]
        names = sorted(set(name(r["Player"]) for r in rows + boards))
        ids = {n: "p" + digest(n)[:24] for n in names}
        participants = [{"id": ids[n], "displayName": n, "isBot": None} for n in names]
        medals = []
        for i, record in enumerate(
            r for r in data.get("events", []) if r.get("Match") == number
        ):
            # Source event field labels are inspected explicitly; no aggregate rows are added.
            recipient = record.get("Player")
            code = record.get("Medal code") or record.get("Medal")
            if not recipient or not code:
                raise ValueError("Event schema needs an explicit Player/Medal mapping.")
            medals.append(
                {
                    "position": i,
                    "code": code,
                    "participantId": ids.get(name(recipient)),
                    "displayName": name(recipient),
                }
            )
        teams = [r for r in data["teams"] if r["Match"] == number]
        scores = [
            {
                "label": teams[i]["Team"] if len(teams) > i else f"Team_{i}",
                "kind": "team",
                "value": m[f"Team {i}"],
            }
            for i in (0, 1)
        ]
        base = {
            "schemaVersion": 1,
            "observationId": digest(
                [event_id, number, "log", event["sourceHash"], source_revision]
            ),
            "matchKey": {
                "collectorId": "tournament-import",
                "sourceGenerationId": event_id,
                "matchStartOffset": int(number),
            },
            "source": "game_log",
            "sourceRevision": source_revision,
            "startedAt": None,
            "endedAt": None,
            "clockStatus": "unknown",
            "completion": "complete",
            "sourceRole": "server",
            "mode": {"family": "koth", "rulesScope": "tournament"},
            "map": m.get("Map"),
            "participants": participants,
            "rounds": [
                {
                    "ordinal": 1,
                    "outcome": "Experience.Outcome.Winner",
                    "winners": [m["Winner"]],
                    "scores": scores,
                }
            ],
            "medals": medals,
            "scope": "tournament#" + event_id,
            "event": event,
            "ingestionKind": "tournament_import",
        }
        validate(base)
        result.append(base)
        if boards:
            enriched = json.loads(canonical(base))
            enriched.update(
                observationId=digest(
                    [
                        event_id,
                        number,
                        "scoreboard",
                        event["sourceHash"],
                        source_revision,
                    ]
                ),
                source="scoreboard",
                rounds=[],
                medals=[],
            )
            for p in enriched["participants"]:
                matching = [r for r in boards if name(r["Player"]) == p["displayName"]]
                if len(matching) == 1:
                    r = matching[0]
                    p["metrics"] = {
                        key: r[field]
                        for key, field in [
                            ("combat.kills", "Kills"),
                            ("combat.deaths", "Deaths"),
                            ("combat.damage", "Damage"),
                            ("experience.xp", "XP"),
                            ("objective.hill_time", "Hill Time"),
                        ]
                        if r.get(field) is not None
                    }
                    p["team"] = r.get("Team")
            validate(enriched)
            result.append(enriched)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--event-id", required=True)
    p.add_argument("--title", required=True)
    p.add_argument("--date", required=True)
    mapping = p.add_mutually_exclusive_group()
    mapping.add_argument("--aliases", type=Path)
    mapping.add_argument("--manifest", type=Path)
    p.add_argument("--revision", type=int, default=1)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    raw = a.data.read_bytes()
    manifest = json.loads(a.manifest.read_text()) if a.manifest else {}
    if manifest and (
        manifest.get("eventId") != a.event_id
        or manifest.get("sourceHash") != hashlib.sha256(raw).hexdigest()
    ):
        raise SystemExit(
            "Manifest event/source hash mismatch; review the input before importing."
        )
    values = convert(
        raw,
        a.event_id,
        a.title,
        a.date,
        json.loads(a.aliases.read_text()) if a.aliases else manifest.get("aliases"),
        a.revision,
        manifest.get("sourceCommit"),
    )
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_bytes(canonical(values))
    print(f"Prepared {len(values)} immutable observations; no uploads performed.")

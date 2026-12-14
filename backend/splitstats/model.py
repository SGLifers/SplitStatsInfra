"""Version-one wire contract and deterministic, source-aware match consolidation."""

import hashlib
import json
import math
import re
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from .names import log_family
from .ties import valid_team_tie

MAX_BODY = 256 * 1024
ID = re.compile(r"^[a-zA-Z0-9_-]{1,96}$")
METRICS = {
    "matches": ("Recorded matches", "count"),
    "medals.total": ("Medals", "count"),
    "combat.kills": ("Kills", "count"),
    "combat.quick_swap_kills": ("Quick-swap kills", "count"),
    "combat.portal_kills": ("Portal kills", "count"),
    "combat.headshot_kills": ("Headshot kills", "count"),
    "performance.mvps": ("MVPs", "count"),
    "performance.team_mvps": ("Team MVPs", "count"),
    "performance.best_on_team": ("Best on team", "count"),
    "social.teabags": ("Teabags", "count"),
    "combat.deaths": ("Deaths", "count"),
    "combat.damage": ("Damage", "points"),
    "combat.assists": ("Assists", "count"),
    "combat.shots_fired": ("Shots fired", "count"),
    "combat.hits": ("Hits", "count"),
    "combat.precision_hits": ("Precision hits", "count"),
    "combat.reloads": ("Reloads", "count"),
    "portals.fired": ("Portals fired", "count"),
    "portals.placed": ("Portals placed", "count"),
    "experience.xp": ("XP", "points"),
    "objective.captures": ("Captures", "count"),
    "objective.hill_time": ("Hill time (seconds)", "seconds"),
    "scoreboard.score": ("Score", "points"),
    "royale.wins": ("Royale wins", "count"),
}


class Problem(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def require(ok, message, status=400):
    if not ok:
        raise Problem(status, message)


def canonical(value):
    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    ).encode()


def digest(value):
    return hashlib.sha256(
        value if isinstance(value, bytes) else canonical(value)
    ).hexdigest()


def identifier(value):
    require(isinstance(value, str) and ID.fullmatch(value), "Invalid identifier.")
    return value


def label(value, maximum=128):
    require(
        isinstance(value, str)
        and 0 < len(value) <= maximum
        and not any(
            unicodedata.category(c) in ("Cc", "Cf", "Cs", "Zl", "Zp") for c in value
        ),
        "Invalid label.",
    )
    return value


def name_key(value):
    normalized = unicodedata.normalize("NFC", label(value).strip()).casefold()
    require(bool(normalized), "Name cannot be blank.")
    return normalized


def timestamp(value):
    if value is None:
        return None
    require(isinstance(value, str) and len(value) <= 40, "Invalid timestamp.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        require(parsed.tzinfo is not None, "Timestamp needs a UTC offset.")
        return parsed.astimezone(timezone.utc).isoformat()
    except ValueError:
        raise Problem(400, "Invalid timestamp.") from None


def validate(value):
    require(isinstance(value, dict), "Expected an observation.")
    allowed = {
        "schemaVersion",
        "observationId",
        "matchKey",
        "source",
        "sourceRevision",
        "startedAt",
        "endedAt",
        "clockStatus",
        "sourceTimestampRaw",
        "completion",
        "sourceRole",
        "mode",
        "modeEvidence",
        "map",
        "participants",
        "rounds",
        "medals",
        "finishReason",
        "authorityLost",
        "scope",
        "event",
        "ingestionKind",
        "scoreboard",
    }
    require(not set(value) - allowed, "Unknown observation fields.")
    require(
        type(value.get("schemaVersion")) is int and value["schemaVersion"] == 1,
        "Unsupported schema version.",
    )
    identifier(value.get("observationId"))
    key = value.get("matchKey", {})
    require(
        isinstance(key, dict)
        and set(key) == {"collectorId", "sourceGenerationId", "matchStartOffset"},
        "Invalid match key.",
    )
    identifier(key["collectorId"])
    identifier(key["sourceGenerationId"])
    require(
        type(key["matchStartOffset"]) is int and key["matchStartOffset"] >= 0,
        "Invalid source offset.",
    )
    require(
        value.get("source") in ("game_log", "scoreboard", "game_memory"),
        "Invalid source.",
    )
    require(
        type(value.get("sourceRevision")) is int
        and 1 <= value["sourceRevision"] <= 1000000,
        "Invalid source revision.",
    )
    require(
        value.get("sourceRole") in ("server", "client", "unknown"),
        "Invalid source role.",
    )
    require(
        value.get("completion") in ("complete", "incomplete"), "Invalid completion."
    )
    require(
        value.get("clockStatus") in ("verified", "unverified", "unknown"),
        "Invalid clock status.",
    )
    start, end = timestamp(value.get("startedAt")), timestamp(value.get("endedAt"))
    require(not (start and end) or start <= end, "Match ends before it starts.")
    mode = value.get("mode")
    require(
        isinstance(mode, dict) and set(mode) == {"family", "rulesScope"},
        "Invalid mode.",
    )
    identifier(mode["family"])
    identifier(mode["rulesScope"])
    if "modeEvidence" in value:
        evidence = value["modeEvidence"]
        require(
            value["source"] == "game_log"
            and isinstance(evidence, list)
            and len(evidence) <= 64,
            "Invalid mode evidence.",
        )
        for name in evidence:
            identifier(name)
    if value.get("map") is not None:
        label(value["map"], 256)
    if "authorityLost" in value:
        require(type(value["authorityLost"]) is bool, "Invalid authority flag.")
    if "sourceTimestampRaw" in value:
        label(value["sourceTimestampRaw"], 128)
    if "finishReason" in value:
        label(value["finishReason"], 128)
    require(
        value.get("scope", "community") == "community"
        or re.fullmatch(r"tournament#[a-zA-Z0-9_-]{1,80}", value.get("scope", "")),
        "Invalid scope.",
    )
    if value.get("event") is not None:
        event = value["event"]
        require(
            isinstance(event, dict)
            and set(event)
            <= {"id", "title", "date", "sourceCommit", "sourceHash", "videos"},
            "Invalid event metadata.",
        )
        identifier(event.get("id"))
        label(event.get("title"), 160)
        require(
            value.get("scope") == "tournament#" + event["id"], "Event scope mismatch."
        )
        timestamp(event.get("date"))
        require(
            isinstance(event.get("videos", {}), dict)
            and len(event.get("videos", {})) <= 100,
            "Invalid event videos.",
        )
        for url in event.get("videos", {}).values():
            require(
                isinstance(url, str)
                and re.fullmatch(
                    r"https://(?:youtu\.be/|www\.youtube\.com/watch\?v=)[a-zA-Z0-9_?=&-]{1,200}",
                    url,
                ),
                "Invalid video URL.",
            )
    participants = value.get("participants")
    if "scoreboard" in value:
        from .scoreboards import validate_scoreboard
        require(value["source"] == "scoreboard" and participants == []
                and mode == {"family": "unknown", "rulesScope": "unknown"}
                and value["clockStatus"] == "unverified"
                and value.get("startedAt") is None and value.get("endedAt") is None,
                "Native scoreboard identities, mode and metrics are derived by the server.")
        require(value["sourceRole"] == "server" and value["completion"] == "complete"
                and not value.get("authorityLost"), "Invalid native scoreboard authority.")
        validate_scoreboard(value["scoreboard"])
    require(
        isinstance(participants, list) and 0 <= len(participants) <= 64,
        "Invalid participants.",
    )
    ids = []
    for p in participants:
        require(
            isinstance(p, dict)
            and set(p) <= {"id", "displayName", "isBot", "team", "metrics"},
            "Invalid participant fields.",
        )
        identifier(p.get("id"))
        ids.append(p["id"])
        label(p.get("displayName"))
        require(p.get("isBot") is None or type(p["isBot"]) is bool, "Invalid bot flag.")
        if p.get("team") is not None:
            label(p["team"], 80)
        metrics = p.get("metrics", {})
        require(isinstance(metrics, dict) and len(metrics) <= 32, "Invalid metrics.")
        for metric, number in metrics.items():
            require(
                metric in METRICS and metric not in ("matches", "medals.total", "royale.wins",
                    "combat.assists", "combat.shots_fired", "combat.hits", "combat.precision_hits",
                    "combat.reloads", "portals.fired", "portals.placed", "combat.headshot_kills", "combat.quick_swap_kills", "combat.portal_kills",
                    "performance.mvps", "performance.team_mvps", "performance.best_on_team", "social.teabags"),
                "Unknown source metric.",
            )
            require(
                number is None
                or type(number) in (int, float)
                and math.isfinite(number)
                and 0 <= number <= 1e12,
                "Invalid metric value.",
            )
            if number is not None and metric not in (
                "combat.damage",
                "objective.hill_time",
            ):
                require(type(number) is int, "Counter must be an integer.")
        require(
            value["source"] != "game_log" or not metrics,
            "Combat/scoreboard metrics cannot be asserted as log facts.",
        )
    require(len(set(ids)) == len(ids), "Duplicate participant IDs.")
    rounds = value.get("rounds", [])
    require(isinstance(rounds, list) and len(rounds) <= 100, "Invalid rounds.")
    for r in rounds:
        require(
            isinstance(r, dict)
            and set(r) <= {"ordinal", "outcome", "reason", "winners", "scores"},
            "Invalid round.",
        )
        require(
            type(r.get("ordinal")) is int and 1 <= r["ordinal"] <= 100,
            "Invalid round ordinal.",
        )
        label(r.get("outcome", "unknown"), 128)
        if "reason" in r:
            label(r["reason"], 128)
        require(
            isinstance(r.get("winners", []), list) and len(r.get("winners", [])) <= 64,
            "Invalid winners.",
        )
        for w in r.get("winners", []):
            label(w)
        require(
            isinstance(r.get("scores", []), list) and len(r.get("scores", [])) <= 128,
            "Invalid scores.",
        )
        for s in r.get("scores", []):
            require(
                isinstance(s, dict) and set(s) == {"label", "kind", "value"},
                "Invalid raw score.",
            )
            label(s["label"])
            require(s["kind"] in ("team", "player"), "Invalid raw score scope.")
            n = s["value"]
            require(
                type(n) in (int, float) and math.isfinite(n) and abs(n) <= 1e12,
                "Invalid raw score value.",
            )
    require(len({r["ordinal"] for r in rounds}) == len(rounds), "Duplicate rounds.")
    medals = value.get("medals", [])
    require(isinstance(medals, list) and len(medals) <= 20000, "Invalid medals.")
    positions = []
    for m in medals:
        require(
            isinstance(m, dict)
            and set(m) <= {"position", "code", "participantId", "displayName"},
            "Invalid medal.",
        )
        require(
            type(m.get("position")) is int and m["position"] >= 0,
            "Invalid medal position.",
        )
        positions.append(m["position"])
        label(m.get("code"), 80)
        require(
            m.get("participantId") is None or m["participantId"] in ids,
            "Invalid medal participant.",
        )
        if m.get("displayName") is not None:
            label(m["displayName"])
    require(len(set(positions)) == len(positions), "Duplicate medal positions.")
    if value["source"] != "game_log":
        require(
            not medals and not rounds, "Enrichment cannot rewrite log medals/outcomes."
        )
    require(len(canonical(value)) <= MAX_BODY, "Observation too large.", 413)
    return value


def match_id(value):
    return digest(value["matchKey"])[:32]


def consolidate(observations):
    """Use the latest revision per source; preserve disagreement across sources."""
    sources = {}
    for value in observations:
        previous = sources.get(value["source"])
        if previous and previous["sourceRevision"] == value["sourceRevision"]:
            require(
                digest(previous) == digest(value), "Conflicting source revision.", 409
            )
        if previous is None or previous["sourceRevision"] < value["sourceRevision"]:
            sources[value["source"]] = value
    base = sources.get("game_log")
    if not base:
        return None
    if "scoreboard" in sources and "scoreboard" in sources["scoreboard"]:
        from .scoreboards import enrich
        sources["scoreboard"] = enrich(sources["scoreboard"], base)
    result = json.loads(canonical(base))
    result["participants"] = []
    require(
        all(
            v["matchKey"] == base["matchKey"]
            and v.get("scope", "community") == base.get("scope", "community")
            for v in sources.values()
        ),
        "Enrichment match/scope mismatch.",
        409,
    )
    base_ids = {p["id"] for p in base["participants"]}
    additional = sources.get("scoreboard", {}).get("additionalParticipants", [])
    derived_ids = {p["id"] for p in additional}
    require(
        all({p["id"] for p in v["participants"]} <= base_ids | (derived_ids if v["source"] == "scoreboard" else set()) for v in sources.values()),
        "Unknown enrichment participant.",
        409,
    )
    for field in ("family", "rulesScope"):
        values = {
            (
                log_family(v)
                if field == "family" and v["source"] == "game_log"
                else v["mode"][field]
            )
            for v in sources.values()
        }
        known = values - {"unknown"}
        if field == "family" and known in ({"deathmatch", "tdm"}, {"deathmatch", "ffa"}):
            known.discard("deathmatch")
        if field == "family" and known == {"domination", "multiteam_domination"}:
            known.discard("domination")
        result["mode"][field] = next(iter(known)) if len(known) == 1 else "unknown"
    native = sources.get("scoreboard", {})
    if "modeFamily" in native:
        result["modeFamily"] = native["modeFamily"]
    if "scoreboardIsFreeForAll" in native:
        result["scoreboardIsFreeForAll"] = native["scoreboardIsFreeForAll"]
    if "modeName" in native:
        result["mode"] = native["mode"].copy()
        result["modeName"] = native["modeName"]
    if "customMap" in native:
        result["customMap"] = native["customMap"].copy()
    if 'scoreboardTeamNames' in native:
        result['scoreboardTeamNames'] = native['scoreboardTeamNames']
    if "scoreboardSummary" in native:
        result["scoreboardSummary"] = native["scoreboardSummary"]
    if "arena" in native:
        result["arena"] = native["arena"]
    seeds = base["participants"] + additional
    names = Counter(name_key(p["displayName"]) for p in seeds)
    for participant in seeds:
        p = dict(participant)
        p["metrics"] = {}
        native_row = next((r for r in native.get("participants", []) if r["id"] == p["id"]), {})
        if "teamIndex" in native_row:
            p["team"] = native_row["team"]
            p["teamIndex"] = native_row["teamIndex"]
        p["metricStatus"] = {}
        p["ambiguousName"] = names[name_key(p["displayName"])] > 1
        rows = [
            next((r for r in v["participants"] if r["id"] == p["id"]), None)
            for v in sources.values()
        ]
        rows = [r for r in rows if r]
        require(
            all(r["displayName"] == p["displayName"] for r in rows),
            "Enrichment participant mismatch.",
            409,
        )
        p["isBot"] = (
            True
            if any(r.get("isBot") is True for r in rows)
            else False if any(r.get("isBot") is False for r in rows) else None
        )
        for key in METRICS:
            values = {
                r.get("metrics", {}).get(key)
                for r in rows
                if r.get("metrics", {}).get(key) is not None
            }
            if len(values) == 1:
                p["metrics"][key] = values.pop()
                p["metricStatus"][key] = "known"
            elif len(values) > 1:
                p["metrics"][key] = None
                p["metricStatus"][key] = "conflicted"
        if 'weaponStats' in native_row:
            from .weapons import known
            p['weaponStats'] = known(native_row['weaponStats'], p['metrics'])
        p["medalsKnown"] = p["id"] in base_ids and not any(
            m.get("participantId") is None
            and m.get("displayName") is not None
            and name_key(m["displayName"]) == name_key(p["displayName"])
            for m in base.get("medals", [])
        )
        p["medalCounts"] = dict(
            Counter(
                m["code"]
                for m in base.get("medals", [])
                if m.get("participantId") == p["id"]
            )
        )
        result["participants"].append(p)
    result["sources"] = sorted(sources)
    outcomes = base.get("rounds", [])
    valid_outcomes = bool(outcomes) and all(
        valid_team_tie(r) or (log_family(base) == "arena_royale" and "Hangman" in base.get("modeEvidence", [])
         and not r.get("scores") and r.get("outcome") == "Experience.Outcome.Winner"
         and r.get("reason") == "Experience.OutcomeReason.Takedown.TeamWipe"
         and bool(r.get("winners")) and all(re.fullmatch(r"Team_[0-9]{1,2}", w) for w in r["winners"]))
        or (r.get("outcome") in ("Experience.Outcome.Winner", "Experience.Outcome.Draw")
        and r.get("scores")
        and (
            r["outcome"].endswith("Draw")
            or r.get("winners")
            and all(w in {s["label"] for s in r["scores"]} for w in r["winners"])
        ))
        for r in outcomes
    )
    result["eligible"] = (
        base["completion"] == "complete"
        and valid_outcomes
        and base["sourceRole"] == "server"
        and not base.get("authorityLost", False)
    )
    return result

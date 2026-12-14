"""Versioned native scoreboard evidence. Never infer metrics from raw scores."""

import copy
import re
import uuid
from collections import Counter

PROFILE = "ue4ss-postgame-v1"
# Only the P2P build exercised by the local capture pilots is interpreted.
BUILDS = {"619e4753e2f68c721764a19afe61b01daee723beaa946ef94ec6bb4e0c7c5747"}
LABELS = {"XP": "experience.xp", "Kills": "combat.kills",
          "Damage": "combat.damage", "Deaths": "combat.deaths"}
INTEGER = re.compile(r"(?:0|[1-9][0-9]*|[1-9][0-9]{0,2}(?:,[0-9]{3})+)$")


def validate_scoreboard(value):
    from .model import require, identifier, label, timestamp

    required = {
        "profile", "gameBuild", "capturedAt", "isFreeForAll", "columns", "rows"
    }
    require(isinstance(value, dict) and required <= set(value) <= required | {"arena", "modeName", "customMap"}, "Invalid native scoreboard fields.")
    if "modeName" in value:
        label(value["modeName"])
        require(bool(value["modeName"].strip()), "Missing mode name.")
    if "customMap" in value:
        custom = value["customMap"]
        required_map = {"name", "fileId", "saveId", "source"}
        require(isinstance(custom, dict) and required_map <= set(custom) <= required_map | {"author"}, "Invalid custom map fields.")
        label(custom["name"])
        if "author" in custom:
            label(custom["author"])
        require(custom["source"] == "host_lobby_map_file_ids", "Invalid custom map source.")
        for key in ("fileId", "saveId"):
            require(isinstance(custom[key], str) and bool(re.fullmatch(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", custom[key]))
                    and uuid.UUID(custom[key]).int != 0, "Invalid custom map ID.")
    if "arena" in value:
        arena = value["arena"]
        require(isinstance(arena, dict) and set(arena) == {"name", "source"}, "Invalid arena metadata.")
        label(arena["name"])
        require(arena["source"] in ("voted_zone", "current_zone"), "Invalid arena source.")
    require(value["profile"] == PROFILE, "Unsupported scoreboard profile.")
    require(isinstance(value["gameBuild"], str)
            and value["gameBuild"].lower() in BUILDS, "Unverified scoreboard game build.")
    require(timestamp(value["capturedAt"]) is not None, "Missing capture timestamp.")
    require(type(value["isFreeForAll"]) is bool, "Invalid FFA flag.")
    columns, rows = value["columns"], value["rows"]
    require(isinstance(columns, list) and 1 <= len(columns) <= 32, "Invalid columns.")
    for column in columns:
        label(column)
    require(isinstance(rows, list) and 1 <= len(rows) <= 64, "Invalid scoreboard roster.")
    ids = set()
    for row in rows:
        required_row = {
            "rowId", "gameName", "isBot", "teamIndex", "cells"
        }
        require(isinstance(row, dict) and required_row <= set(row) <= required_row | {"teamName", "gameTeamId", "nativeCounters", "nativeMatchStats"}, "Invalid native scoreboard row.")
        if "teamName" in row:
            label(row["teamName"])
        if "gameTeamId" in row:
            require(type(row["gameTeamId"]) is int and 0 <= row["gameTeamId"] <= 31, "Invalid game team ID.")
        if "nativeCounters" in row:
            from .native_counters import validate as validate_counters
            validate_counters(row["nativeCounters"], row.get("gameTeamId"))
        if "nativeMatchStats" in row:
            from .native_match_stats import validate as validate_match_stats
            validate_match_stats(row["nativeMatchStats"], row.get("gameTeamId"))
            if "nativeCounters" in row:
                require(row["nativeMatchStats"]["context"] == row["nativeCounters"]["context"],
                        "Native counter contexts disagree.")
        identifier(row["rowId"])
        require(row["rowId"] not in ids, "Duplicate scoreboard row.")
        ids.add(row["rowId"])
        label(row["gameName"])
        require(type(row["isBot"]) is bool, "Invalid scoreboard bot flag.")
        require(type(row["teamIndex"]) is int and 1 <= row["teamIndex"] <= 32,
                "Invalid scoreboard group.")
        require(isinstance(row["cells"], list) and len(columns) <= len(row["cells"]) <= 32,
                "Invalid scoreboard cells.")
        for cell in row["cells"]:
            require(isinstance(cell, str) and len(cell) <= 256
                    and not any(ord(c) < 32 for c in cell), "Invalid display value.")
    for index in {r["teamIndex"] for r in rows}:
        require(len({r.get("teamName") for r in rows if r["teamIndex"] == index}) == 1, "Inconsistent scoreboard team names.")
        require(len({r.get("gameTeamId") for r in rows if r["teamIndex"] == index}) == 1, "Inconsistent game team IDs.")
    require(sum(r.get("nativeMatchStats",{}).get("counts",{}).get("mvps",0) for r in rows)<=1,
            "More than one native match MVP.")
    for group in {r["teamIndex"] for r in rows}:
        for key in ("teamMvps", "bestOnTeam"):
            require(sum(r.get("nativeMatchStats",{}).get("counts",{}).get(key,0)
                        for r in rows if r["teamIndex"]==group)<=1, "More than one native team MVP.")
    groups = {(r['teamIndex'],r['gameTeamId']) for r in rows if 'gameTeamId' in r}
    require(len({g[1] for g in groups}) == len(groups), "Duplicate game team ID across scoreboard groups.")


def enrich(observation, base):
    """Bind only unique observed names to existing log participants, including bots."""
    from .model import require, name_key, digest
    from .names import log_family, memory_mode

    evidence = observation["scoreboard"]
    family = log_family(base)
    require("modeName" in evidence or family in {"deathmatch", "tdm", "ffa", "koth", "takedown", "arena_royale", "multiteam_hotzone", "domination"},
            "Native scoreboard mode is not yet supported.", 409)
    require(base["completion"] == "complete" and base["sourceRole"] == "server"
            and not base.get("authorityLost"), "Scoreboard requires an authoritative completed match.", 409)
    require(base.get("map") == observation.get("map"), "Scoreboard map mismatch.", 409)
    if family == "arena_royale":
        require((base.get("map") or "").startswith("/MAP_Hangman"), "Arena scoreboard requires an Arena Royale world.", 409)
    ffa = evidence["isFreeForAll"]
    groups = {r["teamIndex"] for r in evidence["rows"]}
    if family == "deathmatch":
        family = "ffa" if ffa else "tdm" if len(groups) == 2 else "deathmatch"
    if family == "domination" and not ffa and len(groups) > 2:
        family = "multiteam_domination"
    if "modeName" not in evidence:
        require((family == "ffa") == ffa, "Scoreboard FFA flag conflicts with mode.", 409)
    else:
        require(family not in {"koth", "domination", "multiteam_domination", "takedown", "arena_royale", "multiteam_hotzone"} or not ffa,
                "Scoreboard FFA flag conflicts with mode.", 409)
    labels = dict(LABELS)
    if family == "koth":
        # The displayed integer was confirmed as seconds in the KOTH pilot.
        labels["Hill Time"] = "objective.hill_time"
    if family in {"multiteam_hotzone", "domination", "multiteam_domination"}:
        labels["Captures"] = "objective.captures"
    counts = Counter(evidence["columns"])
    royale_winner = None
    rounds = base.get("rounds", [])
    if family == "arena_royale" and "Hangman" in base.get("modeEvidence", []) and len(rounds) == 1:
        final = rounds[0]
        winners = final.get("winners", [])
        if (final.get("ordinal") == 1 and final.get("outcome") == "Experience.Outcome.Winner"
                and final.get("reason") == "Experience.OutcomeReason.Takedown.TeamWipe"
                and len(winners) == 1 and re.fullmatch(r"Team_[0-9]{1,2}", winners[0])):
            team_id = int(winners[0][5:])
            # Display order and names do not identify game teams. Require the
            # actual winning game ID to occur in this validated native roster.
            if team_id in {row.get("gameTeamId") for row in evidence["rows"]}:
                royale_winner = team_id
    rows_by_name = {}
    for row in evidence["rows"]:
        rows_by_name.setdefault(name_key(row["gameName"]), []).append(row)
    names = Counter(name_key(p["displayName"]) for p in base["participants"])
    participants = []
    def metrics_for(row):
        metrics = {}
        for index, column in enumerate(evidence["columns"]):
            if column not in labels or counts[column] != 1:
                continue
            text = row["cells"][index]
            number = int(text.replace(",", "")) if INTEGER.fullmatch(text) else None
            metrics[labels[column]] = number if number is not None and number <= 10**12 else None
        if royale_winner is not None and "gameTeamId" in row:
            metrics["royale.wins"] = int(row["gameTeamId"] == royale_winner)
        if "nativeCounters" in row:
            from .native_counters import metrics as counter_metrics
            native = counter_metrics(row["nativeCounters"])
            # The verified Gun Game store fills an omitted kill column. It
            # must not overwrite a displayed value (including zero), repair
            # malformed/duplicate columns, or change any other mode's kills.
            if "Kills" in evidence["columns"] or not native_kill_fallback(row, evidence):
                native.pop("combat.kills", None)
            metrics.update(native)
        if "nativeMatchStats" in row:
            from .native_match_stats import metrics as match_metrics
            metrics.update(match_metrics(row["nativeMatchStats"]))
        return metrics
    for participant in base["participants"]:
        key = name_key(participant["displayName"])
        matches = rows_by_name.get(key, [])
        if names[key] != 1 or len(matches) != 1:
            continue
        row = matches[0]
        participants.append({"id": participant["id"], "displayName": participant["displayName"],
                             "isBot": row["isBot"], "metrics": metrics_for(row),
                             **weapon_evidence(row, evidence),
                             **({"team":row.get("teamName", "Team " + str(row["teamIndex"])), "teamIndex":row["teamIndex"]} if not ffa else {})})
    # Arena outcomes omit player score rows and may never name a zero-medal
    # player. A validated native roster can establish an observed participant,
    # but cannot establish a Discord identity. Never bind ambiguous names.
    additional = []
    if family == "arena_royale":
        for row in evidence["rows"]:
            if name_key(row["gameName"]) in names:
                continue
            additional.append({"id": "scoreboard_" + digest(row["rowId"])[:24],
                               "displayName": row["gameName"], "isBot": row["isBot"]})
            participants.append({**additional[-1], "metrics": metrics_for(row), **weapon_evidence(row, evidence),
                                 **({"team":row.get("teamName", "Team " + str(row["teamIndex"])), "teamIndex":row["teamIndex"]} if not ffa else {})})
    result = copy.deepcopy(observation)
    result["participants"] = participants
    result["additionalParticipants"] = additional
    result["mode"] = {"family": family, "rulesScope": "unknown"}
    result["modeFamily"] = family
    result["scoreboardIsFreeForAll"] = ffa
    if "modeName" in evidence:
        mode_id, mode_name = memory_mode(evidence["modeName"], family, ffa, len(groups))
        # Arena semantics require its explicit experience, even with a display label.
        require((mode_id == "arena_royale") == (family == "arena_royale"), "Arena mode evidence conflicts.", 409)
        result["mode"] = {"family": mode_id, "rulesScope": "unknown"}
        result["modeName"] = mode_name
    if "customMap" in evidence:
        result["customMap"] = copy.deepcopy(evidence["customMap"])
    if "arena" in evidence:
        require(family == "arena_royale", "Arena metadata requires Arena Royale.", 409)
        require((base.get("map") or "").startswith("/MAP_Hangman"), "Arena metadata requires an Arena Royale world.", 409)
        result["arena"] = copy.deepcopy(evidence["arena"])
    result["scoreboardSummary"] = {
        "profile": PROFILE, "coveredPlayers": sum(p["isBot"] is False for p in participants),
        "unlinkedRows": len(evidence["rows"]) - len(participants),
        "unmappedColumns": [c for c in evidence["columns"] if c not in labels or counts[c] != 1],
    }
    result['scoreboardTeamNames'] = {} if ffa else {
        'Team_' + str(row['gameTeamId']):row['teamName']
        for row in evidence['rows'] if 'gameTeamId' in row and 'teamName' in row
    }
    return result


def weapon_evidence(row, scoreboard):
    if row.get('isBot') is not False or 'nativeCounters' not in row:
        return {}
    from .weapons import evidence
    counts=[w['counts']['kills'] for w in row['nativeCounters']['weapons'] if 'kills' in w['counts']]
    allow=False
    if scoreboard['columns'].count('Kills')==1:
        text=row['cells'][scoreboard['columns'].index('Kills')]
        displayed=int(text.replace(',', '')) if INTEGER.fullmatch(text) else None
        # Observed TDM Kills cells include assists (KillPlusAssistCount).
        # Keep pure weapon kills distinct from that displayed elimination total.
        assists=[w['counts']['assists'] for w in row['nativeCounters']['weapons'] if 'assists' in w['counts']]
        compatible=displayed==sum(counts) or bool(assists) and displayed==sum(counts)+sum(assists)
        allow=bool(counts) and displayed is not None and displayed<=10**12 and compatible
    elif 'Kills' not in scoreboard['columns']:
        allow=native_kill_fallback(row, scoreboard)
    return {'weaponStats':evidence(row['nativeCounters'], allow_kills=allow)}


def native_kill_fallback(row, scoreboard):
    context=row.get('nativeCounters',{}).get('context',{})
    return (scoreboard['isFreeForAll'] and scoreboard.get('modeName')=='Gun Game'
            and context.get('gameMode')=='PortalWarsGameVariant:GV_GunGame_FFA_Default'
            and context.get('variantCategory')=='VariantCategory.Arena.GunGame'
            and context.get('mapCategory')=='MapCategory.Arena')

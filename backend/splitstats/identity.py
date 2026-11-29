"""Reviewed name registration, including the game's 20-character log spelling."""

from .model import digest, label, name_key, require, timestamp
from .player_names import steam_display_name, match_only


def alias_names(value):
    original = label(value)
    names = [original]
    truncated = original[:20]
    if name_key(truncated) != name_key(original):
        names.append(truncated)
    return names


def overlaps(start, end, other):
    return (end is None or other.get("from") is None or other["from"] < end) and (
        other.get("to") is None or start is None or start < other["to"]
    )


def registrations(service):
    """Private directory of registrations, including pre-truncation schema records."""
    result = []
    for pid, profile in service.store.query("PLAYERS#" + service.guild):
        for _, alias in service.store.query(
            "PLAYERALIASES#" + service.guild + "#" + pid
        ):
            result.append(
                {
                    **alias,
                    "discordId": profile["discordId"],
                    "displayName": profile["displayName"],
                }
            )
    return result


def check_alias(service, game_name, discord, start=None, end=None, known=None):
    require(not match_only(game_name), "Match-only names cannot be assigned a personal profile.")
    keys = {name_key(v) for v in alias_names(game_name)}
    for other in registrations(service) if known is None else known:
        if other["discordId"] == discord or not overlaps(start, end, other):
            continue
        if keys.intersection(name_key(v) for v in alias_names(other["spelling"])):
            require(
                False,
                "Full name or its 20-character log name is already assigned in that interval. Use per-match resolution for a shared log name.",
                409,
            )


def alias_operations(service, body, pid, jid, created):
    full = name_key(body["gameName"])
    names = alias_names(body["gameName"])
    apk = "ALIAS#" + service.guild + "#" + digest(full)
    primary = service.store.query(apk)
    operations = []
    if body["action"] == "alias-remove":
        owned = [
            (key, value)
            for key, value in primary
            if value["playerId"] == pid
            and name_key(value["spelling"]) == full
            and (not value.get("to") or value.get("retiredBy") == jid)
        ]
        require(
            owned,
            "No active registration found. Use its original registered name.",
            404,
        )
        for key, value in owned:
            end = timestamp(body.get("effectiveTo")) or created
            require(
                not value.get("from") or value["from"] < end,
                "Alias cannot end before it starts.",
            )
            value = {
                **value,
                "to": end,
                "retiredBy": jid,
                "matchNames": alias_names(value["spelling"]),
            }
            for spelling in value["matchNames"]:
                operations.append(
                    (
                        "put",
                        "ALIAS#" + service.guild + "#" + digest(name_key(spelling)),
                        key,
                        value,
                    )
                )
            operations.append(
                (
                    "put",
                    "PLAYERALIASES#" + service.guild + "#" + pid,
                    digest(full) + "#" + key,
                    value,
                )
            )
        return operations
    start, end = timestamp(body.get("effectiveFrom")), timestamp(
        body.get("effectiveTo")
    )
    check_alias(service, body["gameName"], body["discordId"], start, end)
    for spelling in names:
        for _, other in service.store.query(
            "ALIAS#" + service.guild + "#" + digest(name_key(spelling))
        ):
            require(
                not overlaps(start, end, other) or other["playerId"] == pid,
                "Alias is already assigned in that interval.",
                409,
            )
    profile = service.store.get("PLAYERS#" + service.guild, pid) or {}
    operations.append(
        (
            "put",
            "PLAYERS#" + service.guild,
            pid,
            {
                "playerId": pid,
                "discordId": body["discordId"],
                "steamName": body["gameName"],
                "displayName": steam_display_name(body["gameName"]),
            },
        )
    )
    key = next(
        (
            key
            for key, other in primary
            if other["playerId"] == pid
            and name_key(other["spelling"]) == full
            and other.get("from") == start
            and other.get("to") == end
        ),
        jid,
    )
    alias = {
        "playerId": pid,
        "spelling": body["gameName"],
        "matchNames": names,
        "from": start,
        "to": end,
    }
    for spelling in names:
        operations.append(
            (
                "put",
                "ALIAS#" + service.guild + "#" + digest(name_key(spelling)),
                key,
                alias,
            )
        )
    operations.append(
        (
            "put",
            "PLAYERALIASES#" + service.guild + "#" + pid,
            digest(full) + "#" + key,
            alias,
        )
    )
    return operations

"""Friendly map labels and conservative classification from explicit log facts."""

import re

EXPERIENCES = {
    "KOTH": "koth",
    "Domination": "domination",
    "Takedown": "takedown",
    "Hangman": "arena_royale",
    "Firecracker": "firecracker",
    "GunGame": "gungame",
    "Hotzone": "hotzone",
    "MultiteamHotzone": "multiteam_hotzone",
    "TeabagConfirmed": "teabag_confirmed",
    "Splitball": "splitball",
    "Deathmatch": "deathmatch",
}
MODE_LABELS = {
    "koth": "King of the Hill",
    "domination": "Domination",
    "multiteam_domination": "Multi-team Domination",
    "takedown": "Takedown",
    "arena_royale": "Arena Royale",
    "firecracker": "Firecracker",
    "gungame": "Gun Game",
    "hotzone": "Hotzone",
    "multiteam_hotzone": "Multi-team Hotzone",
    "teabag_confirmed": "Teabag Confirmed",
    "splitball": "Splitball",
    "deathmatch": "Deathmatch",
    "tdm": "Team Deathmatch",
    "ffa": "FFA Deathmatch",
    "unknown": "Unknown mode",
}


def memory_mode(name, log_mode, ffa, groups):
    """Displayed base-mode name, without extended variant names or rule overrides."""
    key = re.sub(r"^multi[ -]+team", "multiteam", name.strip().casefold())
    key = re.sub(r"[^a-z0-9]+", "_", key).strip("_")
    aliases = {"king_of_the_hill": "koth", "team_deathmatch": "tdm", "ffa_deathmatch": "ffa"}
    key = aliases.get(key, key)
    if key == "domination" and not ffa and groups > 2:
        return "multiteam_domination", "Multi-team Domination"
    if key == "tdm" and not ffa and groups > 2:
        return "multiteam_deathmatch", "Multi-team Deathmatch"
    if not key or len(key) > 96:
        return log_mode, name
    return key, name


def map_label(value):
    if not value or not value.startswith("/"):
        return value  # Already supplied display names, including custom maps.
    name = value.split("?", 1)[0].rstrip("/").rsplit("/", 1)[-1]
    name = re.sub(r"^UEDPIE_\d+_", "", name).split(".", 1)[0]
    name = re.sub(r"^(?:MAP_|Map_)", "", name)
    name = re.sub(r"^MultiTeam_", "", name)
    name = re.sub(r"_Main$", "", name)
    name = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name)
    name = re.sub(r"(?<=[A-Za-z])(?=\d)", " ", name)
    name = re.sub(r"\bV (\d)", r"V\1", name)
    return name.replace("_", " ").strip() or value


def log_family(value):
    families = {
        EXPERIENCES[name]
        for name in value.get("modeEvidence", [])
        if name in EXPERIENCES
    }
    # Generic Deathmatch implements several modes. Takedown has an explicit
    # outcome namespace and objective medal, including in older observations.
    if "arena_royale" not in families and (any(
        r.get("reason", "").startswith("Experience.OutcomeReason.Takedown.")
        for r in value.get("rounds", [])
    ) or any(m["code"] == "MD_Takedown_TeamWipe" for m in value.get("medals", []))):
        families.add("takedown")
    declared = value["mode"]["family"]
    if declared != "unknown" and not (declared == "takedown" and "arena_royale" in families):
        families.add(declared)
    if len(families) > 1:
        families.discard("deathmatch")
    return next(iter(families)) if len(families) == 1 else "unknown"

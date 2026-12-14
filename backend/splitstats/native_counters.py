"""Named, bounded per-weapon counters; runtime pointers/indices are never accepted."""
import re

PROFILE = "gf1047-weapon-counts-v1"
COUNTERS = {
    "kills": "combat.kills", "headshotKills": "combat.headshot_kills",
    "assists": "combat.assists", "shotsFired": "combat.shots_fired",
    "hits": "combat.hits", "precisionHits": "combat.precision_hits",
    "reloads": "combat.reloads", "portalsFired": "portals.fired",
    "portalsPlaced": "portals.placed",
}
CONTEXT = {"team", "gameMode", "variantCategory", "map", "mapCategory", "faction"}
ITEM = re.compile(r"(?:loadoutitem|dependentloadoutitem):[0-9a-f]{32}$", re.I)


def validate(value, game_team_id=None):
    from .model import require, label
    require(isinstance(value, dict) and set(value) == {"profile", "context", "weapons"}
            and value["profile"] == PROFILE, "Invalid native counter profile.")
    validate_context(value["context"], game_team_id)
    context = value["context"]
    weapons = value["weapons"]
    require(isinstance(weapons, list) and 1 <= len(weapons) <= 64, "Invalid native weapon count.")
    seen, totals = set(), {}
    for weapon in weapons:
        require(isinstance(weapon, dict) and set(weapon) == {"item", "counts"}, "Invalid native weapon fields.")
        item = weapon["item"]
        require(isinstance(item, str) and bool(ITEM.fullmatch(item)) and item.casefold() not in seen,
                "Duplicate or invalid native weapon.")
        seen.add(item.casefold())
        counts = weapon["counts"]
        require(isinstance(counts, dict) and bool(counts) and set(counts) <= COUNTERS.keys(),
                "Unknown native count fields.")
        if "kills" in counts:
            require(context["gameMode"] == "PortalWarsGameVariant:GV_GunGame_FFA_Default"
                    and context["variantCategory"] == "VariantCategory.Arena.GunGame"
                    and context["mapCategory"] == "MapCategory.Arena",
                    "Native kills require the verified Gun Game context.")
        for key, count in counts.items():
            require(type(count) is int and 0 <= count <= 10**12, "Invalid native counter value.")
            totals[key] = totals.get(key, 0) + count
            require(totals[key] <= 10**12, "Native counter total exceeds limit.")
    return value


def metrics(value):
    """Sum only existing entries for disjoint weapons with one shared context.

    An absent counter has no metric; explicit native zero remains zero.
    No accuracy ratio or cross-field inequality is inferred across weapons.
    """
    totals = {}
    for weapon in value["weapons"]:
        for key, count in weapon["counts"].items():
            metric = COUNTERS[key]
            totals[metric] = totals.get(metric, 0) + count
    return totals


def validate_context(context, game_team_id=None):
    from .model import require, label
    require(isinstance(context, dict) and CONTEXT <= set(context) <= CONTEXT | {"platform", "biome"},
            "Invalid native counter context.")
    for text in context.values():
        label(text, 256)
        require(bool(text.strip()), "Empty native context value.")
    require(bool(re.fullmatch(r"0|[1-9][0-9]{0,2}", context["team"]))
            and int(context["team"]) <= 255, "Invalid native counter team.")
    require(game_team_id is None or int(context["team"]) == game_team_id,
            "Native counter team mismatch.")
    require(context["gameMode"].startswith("PortalWarsGameVariant:GV_")
            and context["map"].startswith("GF1047MapData:"), "Invalid native match context.")
    if "biome" in context:
        require(context["gameMode"].startswith("PortalWarsGameVariant:GV_Hangman_")
                and context["map"].startswith("GF1047MapData:MapData_Hangman")
                and context["mapCategory"] == "MapCategory.Hangman"
                and context["variantCategory"] == "VariantCategory.Hangman",
                "Biome context requires Arena Royale.")

"""Player/match counters from the full native stat store, without weapon scope."""
from .native_counters import validate_context

PROFILE = "gf1047-match-counts-v1"
COUNTERS = {"mvps":"performance.mvps", "teamMvps":"performance.team_mvps",
            "bestOnTeam":"performance.best_on_team", "teabags":"social.teabags",
            "quickSwapKills":"combat.quick_swap_kills", "portalKills":"combat.portal_kills"}


def validate(value, game_team_id=None):
    from .model import require
    require(isinstance(value, dict) and set(value)=={"profile","context","counts"}
            and value["profile"]==PROFILE, "Invalid native match-stat fields.")
    validate_context(value["context"], game_team_id)
    counts=value["counts"]
    require(isinstance(counts,dict) and bool(counts) and set(counts)<=COUNTERS.keys(),
            "Unknown native match counters.")
    for key, count in counts.items():
        require(type(count) is int and 0<=count<=(1 if key in ("mvps","teamMvps","bestOnTeam") else 10**12),
                "Invalid native match counter value.")
    return value


def metrics(value):
    return {COUNTERS[key]:count for key,count in value["counts"].items()}

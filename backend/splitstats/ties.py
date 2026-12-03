"""Observed native timed team tie; preserve its wire tag and derive a draw."""
import re

TAG = "Experience.Outcome.Tie.AllParticipants"


def valid_team_tie(round_):
    if round_.get("outcome") != TAG or round_.get("reason") != "Experience.OutcomeReason.Timeout.Normal":
        return False
    teams = [s for s in round_.get("scores", []) if s["kind"] == "team"]
    winners = round_.get("winners", [])
    labels = {s["label"] for s in teams}
    return (2 <= len(teams) <= 32 and len(labels) == len(teams)
            and len(winners) == len(teams) and len(set(winners)) == len(winners)
            and set(winners) == labels
            and all(re.fullmatch(r"Team_(?:[0-9]|[12][0-9]|3[01])", name) for name in labels)
            and len({s["value"] for s in teams}) == 1)


def is_draw(round_):
    return round_.get("outcome") == "Experience.Outcome.Draw" or valid_team_tie(round_)

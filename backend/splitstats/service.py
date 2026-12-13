"""Durable intake and idempotent indexing. Public reads never query match archives."""

from .player_names import match_only, profile_name
import json
import base64
import time
import uuid
from contextlib import nullcontext
from collections import Counter
from datetime import datetime, timezone
from .model import (
    Problem,
    canonical,
    consolidate,
    digest,
    identifier,
    label,
    match_id,
    name_key,
    require,
    timestamp,
    validate,
    METRICS,
)


from .identity import alias_names, alias_operations
from .names import map_label, MODE_LABELS
from .ratios import paired_totals, calculated_boards, CALCULATED
from .player_views import profile_views, playlist
from .player_outcomes import player_outcome
from .relationships import match_relationships, relationship_summary, public_recent


class Service:
    def __init__(self, store, guild, enqueue=lambda message: None, clock=time.time):
        self.store, self.guild, self.enqueue, self.clock = (
            store,
            identifier(guild),
            enqueue,
            clock,
        )
        self.enabled = True
        self.initial_paused = False

    def now(self):
        return datetime.fromtimestamp(self.clock(), timezone.utc).isoformat()

    def seasons(self):
        records = dict(self.store.query("SEASONS#" + self.guild))
        records.setdefault("initial", {"id": "initial", "label": "P2P", "from": None, "to": None})
        records["initial"] = {**records["initial"], "label": "P2P"}
        active = (self.store.get("CONTROL#SEASON#" + self.guild) or {"id": "initial"})["id"]
        return {"active": active, "seasons": [{**v, "active": k == active} for k, v in sorted(records.items())]}

    def start_season(self, body, actor):
        self.available()
        require(isinstance(body, dict) and set(body) == {"id", "label"}, "Invalid season.")
        sid = identifier(body["id"])
        label(body["label"], 80)
        with self.store.lock(self.guild):
            self.available()
            current = self.seasons()
            if current["active"] == sid:
                existing = next(v for v in current["seasons"] if v["id"] == sid)
                require(existing["label"] == body["label"], "Season identity conflict.", 409)
                return current
            require(sid not in {v["id"] for v in current["seasons"]}, "Season ID already used.", 409)
            now = self.now()
            previous = next(v for v in current["seasons"] if v["active"])
            previous.pop("active", None)
            previous["to"] = now
            self.store.transact([
                ("put", "SEASONS#" + self.guild, previous["id"], previous),
                ("put", "SEASONS#" + self.guild, sid, {**body, "from": now, "to": None}),
                ("put", "CONTROL#SEASON#" + self.guild, "META", {"id": sid}),
                ("put", "AUDIT#" + self.guild, "season-" + sid, {"actor": actor, "request": body, "createdAt": now}),
            ])
        return self.seasons()

    def _season_id(self, when):
        matches = [s["id"] for s in self.seasons()["seasons"]
                   if (not s["from"] or s["from"] <= when) and (not s["to"] or when < s["to"])]
        require(len(matches) == 1, "Season interval is ambiguous.", 409)
        return matches[0]

    def paused(self):
        return bool(
            (self.store.get("CONTROL#BUDGET") or {"paused": self.initial_paused}).get(
                "paused"
            )
        )

    def available(self):
        require(
            self.enabled and not self.paused(),
            "Statistics are disabled or paused.",
            503,
        )

    def receive(self, value, actor, importer=False):
        self.available()
        validate(value)
        require(
            importer or value.get("scope", "community") == "community",
            "Only admins may import tournaments.",
            403,
        )
        oid = value["observationId"]
        key = "RECEIPTS#" + self.guild
        body = canonical(value)
        sha = digest(body)
        prior = self.store.get(key, oid)
        if prior:
            require(
                prior["actor"] == actor and prior["hash"] == sha,
                "Observation identity conflict.",
                409,
            )
            if prior["status"] in ("received", "processing"):
                self.store.put(
                    "PENDING#" + self.guild, oid, {"kind": "observation", "id": oid}
                )
                self.enqueue({"kind": "observation", "id": oid})
            return self.receipt(oid, actor)
        collector = "COLLECTOR#" + self.guild + "#" + value["matchKey"]["collectorId"]
        self.store.put(collector, "META", {"actor": actor}, absent=True)
        require(
            self.store.get(collector)["actor"] == actor,
            "Collector belongs to another account.",
            403,
        )
        path = "observations/" + self.guild + "/" + oid + "/" + sha + ".json"
        self.store.archive(path, body)
        self.store.put(
            key,
            oid,
            {
                "id": oid,
                "actor": actor,
                "hash": sha,
                "path": path,
                "status": "received",
                "receivedAt": self.now(),
            },
            absent=True,
        )
        prior = self.store.get(key, oid)
        require(
            prior["actor"] == actor and prior["hash"] == sha,
            "Observation identity conflict.",
            409,
        )
        self.store.put("PENDING#" + self.guild, oid, {"kind": "observation", "id": oid})
        self.enqueue({"kind": "observation", "id": oid})
        return self.receipt(oid, actor)

    def receipt(self, oid, actor):
        r = self.store.get("RECEIPTS#" + self.guild, identifier(oid))
        require(r and r["actor"] == actor, "Receipt not found.", 404)
        return {
            k: r[k]
            for k in ("id", "status", "receivedAt", "processedAt", "reason")
            if k in r
        }

    def process(self, message):
        self.available()
        # Reconciliation and SQS redelivery can leave many copies of a finished
        # observation. They must not contend with new indexing for the guild
        # lease or consume repeated busy retries before being acknowledged.
        if message.get("kind") != "admin":
            oid = identifier(message.get("id"))
            receipt = self.store.get("RECEIPTS#" + self.guild, oid)
            if receipt and receipt["status"] in ("published", "rejected", "needs_review"):
                self.store.delete("PENDING#" + self.guild, oid)
                return receipt
        with self.store.lock(self.guild):
            self.available()
            if message.get("kind") == "admin":
                try:
                    return self._admin(message["id"])
                except Problem as error:
                    if error.status not in (400, 404, 409):
                        raise
                    job = self.store.get("JOBS#" + self.guild, message["id"])
                    require(job is not None, "Job missing.", 404)
                    job.update(
                        status="rejected", reason=str(error), processedAt=self.now()
                    )
                    self.store.put("JOBS#" + self.guild, message["id"], job)
                    self.store.delete("PENDING#" + self.guild, message["id"])
                    return job
            oid = identifier(message.get("id"))
            key = "RECEIPTS#" + self.guild
            receipt = self.store.get(key, oid)
            require(receipt is not None, "Receipt missing.", 404)
            if receipt["status"] in ("published", "rejected", "needs_review"):
                self.store.delete("PENDING#" + self.guild, oid)
                return receipt
            receipt["status"] = "processing"
            self.store.put(key, oid, receipt)
            value = json.loads(self.store.read_archive(receipt["path"]))
            require(digest(value) == receipt["hash"], "Archive integrity failed.", 409)
            validate(value)
            mid = match_id(value)
            pk = "MATCHOBS#" + self.guild + "#" + mid
            self.store.put(pk, oid, value)
            try:
                values = self.store.query(pk)
                if value["source"] == "game_log":
                    # An enrichment delivered first must not prevent its base log
                    # from publishing if its mode/map turns out to be incompatible.
                    for other_id, other in values:
                        if other["source"] != "scoreboard" or "scoreboard" not in other:
                            continue
                        try:
                            consolidate([value, other])
                        except Problem as error:
                            if error.status not in (400, 409):
                                raise
                            self.store.delete(pk, other_id)
                            rejected = self.store.get(key, other_id)
                            rejected.update(status="rejected", reason=str(error), processedAt=self.now())
                            self.store.put(key, other_id, rejected)
                            self.store.delete("PENDING#" + self.guild, other_id)
                    values = self.store.query(pk)
                match = consolidate([v for _, v in values])
                if match is None:
                    receipt["status"] = "received"
                    receipt["reason"] = "Awaiting game-log observation."
                else:
                    # Persist the contribution boundary before expensive public
                    # projections. A timed-out retry resumes dirty scopes rather
                    # than re-dirtying scopes already published successfully.
                    revision = digest(match)
                    if receipt.get("indexedRevision") != revision:
                        self._index(mid, match, receipt["receivedAt"], publish=False)
                        receipt["indexedRevision"] = revision
                        self.store.put(key, oid, receipt)
                    if not self.store.query("REBUILD#" + self.guild):
                        self._publish_dirty()
                    self._finish_waiting_receipts(mid, match)
                    receipt["status"] = (
                        "published" if match["eligible"] else "needs_review"
                    )
                    receipt.pop("reason", None)
            except Problem as error:
                if error.status not in (400, 409):
                    raise
                self.store.delete(pk, oid)
                receipt["status"] = "rejected"
                receipt["reason"] = str(error)
            receipt["processedAt"] = self.now()
            self.store.put(key, oid, receipt)
            if receipt["status"] != "received":
                self.store.delete("PENDING#" + self.guild, oid)
            return receipt

    def reconcile(self):
        if not self.enabled or self.paused():
            return 0
        count = 0
        for _, message in self.store.query("PENDING#" + self.guild):
            self.enqueue(message)
            count += 1
        return count

    def _resolve(self, p, when, mid=None):
        if p.get("isBot") is True:
            return None
        override = (
            self.store.get("RESOLVE#" + self.guild + "#" + mid, p["id"])
            if mid
            else None
        )
        if override:
            return override["playerId"]
        if p.get("ambiguousName"):
            return None
        key = "ALIAS#" + self.guild + "#" + digest(name_key(p["displayName"]))
        matches = [
            v["playerId"]
            for _, v in self.store.query(key)
            if (not v.get("from") or v["from"] <= when)
            and (not v.get("to") or when < v["to"])
        ]
        return matches[0] if len(set(matches)) == 1 else None

    def _summary(self, mid, m, when):
        from .outcomes import match_result
        correction = self.store.get("MAPCORRECTIONS#" + self.guild, mid) or {}
        display_map = correction.get("displayName") if correction.get("sourceMap") == m.get("map") else None
        if not display_map and m.get("customMap"):
            display_map = m["customMap"]["name"]
        if not display_map and m["mode"]["family"] == "arena_royale":
            name = m.get("arena", {}).get("name")
            display_map = (name.title() if name.isupper() else name) if name else "Arena unknown"
        return {
            "id": mid,
            "mode": m["mode"]["family"],
            "modeLabel": m.get("modeName") or MODE_LABELS.get(m["mode"]["family"], m["mode"]["family"]),
            "rulesScope": m["mode"]["rulesScope"],
            "map": display_map or map_label(m.get("map")),
            **({"customMap": m["customMap"]} if m.get("customMap") else {}),
            "endedAt": timestamp(m.get("endedAt")),
            "receivedAt": when,
            "clockStatus": m["clockStatus"],
            "completion": m["completion"],
            "sources": m["sources"],
            "result": match_result(m),
            **({"scoreboard": m["scoreboardSummary"]} if "scoreboardSummary" in m else {}),
            "sortTime": (
                timestamp(m.get("endedAt"))
                if m["clockStatus"] == "verified" and m.get("endedAt")
                else when
            ),
            "scope": m.get("scope", "community"),
        }

    def correct_map(self, mid, display_name, expected_map, actor):
        """Operator-reviewed label for one retained match; original evidence stays intact."""
        self.available()
        identifier(mid)
        label(display_name, 128)
        label(expected_map, 256)
        label(actor, 256)
        with self.store.lock(self.guild):
            self.available()
            record = self.store.get("MATCHES#" + self.guild, mid)
            require(record is not None, "Match not found.", 404)
            require(record["match"].get("map") == expected_map, "Recorded map changed; review again.", 409)
            correction = {"displayName": display_name, "sourceMap": expected_map,
                          "source": "host_report", "actor": actor, "reviewedAt": self.now()}
            self.store.transact([
                ("put", "MAPCORRECTIONS#" + self.guild, mid, correction),
                ("put", "AUDIT#" + self.guild, "map-" + mid + "-" + digest([display_name, expected_map])[:16], correction),
            ])
            self._index(mid, record["match"], record["receivedAt"])
            return {"matchId": mid, "map": display_name, "source": "host_report"}

    def _projection_key(self, participant, when, mid, scope):
        """Read-only identity used by indexing and derived projection refreshes."""
        linked = self._resolve(participant, when, mid)
        if linked or scope != "community" or participant.get("isBot") is not False:
            return linked
        ambiguous = participant.get("ambiguousName", False)
        basis = ["match_participant", mid, participant["id"]] if ambiguous else ["game_name", name_key(participant["displayName"])]
        return "unlinked_" + digest([self.guild, *basis])[:32]

    def _projection_player(self, participant, when, mid, scope):
        """Provisional game-name statistics never establish a Discord identity."""
        pid = self._projection_key(participant, when, mid, scope)
        if not pid:
            return None
        if not pid.startswith('unlinked_'):
            return pid
        if not self.store.get("PLAYERS#" + self.guild, pid):
            self.store.put("PLAYERS#" + self.guild, pid, {
                "playerId": pid, "displayName": participant["displayName"],
                "identityStatus": "unlinked", "identityBasis": "match_participant" if participant.get('ambiguousName') else "game_name",
            })
        return pid

    @staticmethod
    def _identity_fields(profile):
        return {"identityStatus": "unlinked", "identityBasis": profile["identityBasis"]} if profile.get("identityStatus") == "unlinked" else {}

    def _index(self, mid, m, received, publish=True):
        scope = m.get("scope", "community")
        mode = m["mode"]["family"]
        rules = m["mode"]["rulesScope"]
        mode_scope = scope + "~" + mode + "~" + rules
        old = self.store.get("MATCHES#" + self.guild, mid) or {}
        summary = self._summary(mid, m, old.get("receivedAt", received))
        when = (
            timestamp(m.get("endedAt"))
            if m["clockStatus"] == "verified" and m.get("endedAt")
            else summary["receivedAt"]
        )
        season = (old.get("seasonId") or self._season_id(when)) if scope == "community" else None
        aggregate_scopes = {scope} | ({"season#" + season} if season else set())
        mode_scopes = {s + "~" + mode + "~" + rules for s in aggregate_scopes}
        summary["seasonId"] = season
        participants = {}
        identities = {}
        for p in m["participants"]:
            observed_key = name_key(p["displayName"])
            previous = self.store.get("OBSERVEDNAMES#" + self.guild, observed_key)
            if not previous or previous["lastSeen"] <= when:
                self.store.put(
                    "OBSERVEDNAMES#" + self.guild,
                    observed_key,
                    {
                        "gameName": p["displayName"],
                        "lastSeen": when,
                        "matchId": mid,
                        "isBot": p.get("isBot"),
                        "ambiguous": bool(p.get("ambiguousName")),
                    },
                )
            self.store.put(
                "NAMES#" + self.guild + "#" + digest(name_key(p["displayName"])),
                mid,
                {"matchId": mid},
            )
            pid = self._projection_player(p, when, mid, scope)
            identities[p["id"]] = pid
            if pid:
                # Two same-account participants cannot silently double a match's totals.
                if pid in participants:
                    participants[pid] = None
                else:
                    participants[pid] = p
        all_players = set(old.get("indexedPlayers", [])) | set(participants)
        summary["playerCount"] = sum(p.get("isBot") is False or bool(identities.get(p["id"])) for p in m["participants"] if p.get("isBot") is not True)
        scopes = set(old.get("indexedScopes", [])) | aggregate_scopes | mode_scopes
        # Persist dirty ownership before changing contributions; retry repairs interrupted work.
        self.store.put(
            "MATCHES#" + self.guild,
            mid,
            {
                "match": m,
                "receivedAt": summary["receivedAt"],
                "indexedPlayers": sorted(all_players),
                "indexedScopes": sorted(scopes),
                "seasonId": season,
            },
        )
        for scope_key in scopes:
            dirty = self.store.get("DIRTY#" + self.guild, scope_key) or {"players": []}
            self.store.put(
                "DIRTY#" + self.guild,
                scope_key,
                {"players": sorted(set(dirty["players"]) | all_players)},
            )
        relationship_roster = {pid:p for pid,p in participants.items() if p and not match_only(profile_name(self.store.get('PLAYERS#'+self.guild,pid)))}
        relationships = match_relationships(m, relationship_roster)
        for pid in sorted(all_players):
            p = participants.get(pid)
            for s in sorted(scopes):
                current = None
                if p and m["eligible"] and s in aggregate_scopes | mode_scopes:
                    metrics = {
                        "matches": 1,
                        **(
                            {"medals.total": sum(p["medalCounts"].values())}
                            if p["medalsKnown"]
                            else {}
                        ),
                        **{k: v for k, v in p["metrics"].items() if v is not None},
                    }
                    if s in aggregate_scopes:
                        metrics = {
                            k: v
                            for k, v in metrics.items()
                            if not k.startswith(("objective.", "scoreboard."))
                        }
                    current = {
                        **summary,
                        **self._identity_fields(self.store.get("PLAYERS#" + self.guild, pid) or {}),
                        "metrics": metrics,
                        "medals": p["medalCounts"],
                        "metricStatus": p["metricStatus"],
                        "displayName": profile_name(self.store.get('PLAYERS#'+self.guild,pid)) or p['displayName'],
                        "outcome": player_outcome(m, p),
                        "relationships": relationships.get(pid, {}),
                        **({'weaponStats':p['weaponStats']} if 'weaponStats' in p else {}),
                        "pair": (
                            [
                                p["metrics"]["combat.kills"],
                                p["metrics"]["combat.deaths"],
                            ]
                            if all(
                                p["metrics"].get(x) is not None
                                for x in ("combat.kills", "combat.deaths")
                            )
                            else None
                        ),
                    }
                self._contribute(pid, s, mid, current)
        recent_scopes = aggregate_scopes | mode_scopes
        old_recent = set(old.get("indexedScopes", [])) | set(old.get("recentScopes", [])) | set(old.get("modeScopes", [])) | ({old["modeScope"]} if old.get("modeScope") else set())
        for old_mode in old_recent - recent_scopes:
            self.store.delete("MODEMATCHES#" + self.guild + "#" + old_mode, mid)
        if m["eligible"]:
            # Bot participants stay private; do not expose their rows in recent summaries.
            detail = [
                {
                    "displayName": profile_name(self.store.get('PLAYERS#'+self.guild, identities[p['id']])) if identities.get(p['id']) and not match_only(p['displayName']) else p['displayName'],
                    "metrics": p["metrics"],
                    "metricStatus": p["metricStatus"],
                    "medals": p["medalCounts"],
                    "team": p.get("team"),
                    **({"teamIndex":p["teamIndex"]} if "teamIndex" in p else {}),
                    "medalsKnown": p["medalsKnown"],
                    **({'weaponStats':p['weaponStats']} if 'weaponStats' in p else {}),
                    **({"playerId": pid, **self._identity_fields(self.store.get("PLAYERS#" + self.guild, pid) or {})}
                       if (pid := identities[p["id"]]) and participants.get(pid) is p and not match_only(p['displayName']) else {}),
                }
                for p in m["participants"]
                if p.get("isBot") is not True
                and (p.get("isBot") is False or self._resolve(p, when, mid))
            ]
            for s in recent_scopes:
                self.store.put("MODEMATCHES#" + self.guild + "#" + s, mid, {**summary, "players": detail})
        else:
            for s in recent_scopes:
                self.store.delete("MODEMATCHES#" + self.guild + "#" + s, mid)
        if publish and not self.store.query("REBUILD#" + self.guild):
            self._publish_dirty()
        record = self.store.get("MATCHES#" + self.guild, mid)
        record["modeScope"] = mode_scope
        record["modeScopes"] = sorted(mode_scopes)
        record["recentScopes"] = sorted(recent_scopes)
        self.store.put("MATCHES#" + self.guild, mid, record)
        if m.get("event"):
            e = m["event"]
            self.store.put("EVENTS#" + self.guild, e["id"], {**e, "scope": scope})
        if publish:
            self._finish_waiting_receipts(mid, m)

    def _finish_waiting_receipts(self, mid, m):
        # Revisit enrichments that arrived first only after publishing succeeds.
        for oid, _ in self.store.query("MATCHOBS#" + self.guild + "#" + mid):
            rec = self.store.get("RECEIPTS#" + self.guild, oid)
            if (
                rec["status"] == "received"
                and rec.get("reason") == "Awaiting game-log observation."
            ):
                candidate = json.loads(self.store.read_archive(rec["path"]))
                if match_id(candidate) == mid:
                    rec["status"] = "published" if m["eligible"] else "needs_review"
                    rec.pop("reason", None)
                    self.store.put("RECEIPTS#" + self.guild, oid, rec)
                    self.store.delete("PENDING#" + self.guild, oid)

    def _publish_dirty(self):
        # Historical match outcomes and peer identities do not change while the
        # guild lease is held. Reuse them across all-time/season/mode views;
        # never retain this cache beyond the current publication attempt.
        calculations, people = {}, {}
        for scope, dirty in self.store.query("DIRTY#" + self.guild):
            self._publish(scope, dirty["players"], calculations, people)
            self.store.delete("DIRTY#" + self.guild, scope)

    def _contribute(self, pid, scope, mid, current):
        cpk = "CONTRIB#" + self.guild + "#" + pid + "#" + scope
        tpk = "TOTALS#" + self.guild + "#" + scope
        prior = self.store.get(cpk, mid)
        if prior == current:
            return
        total = self.store.get(tpk, pid) or {
            "playerId": pid,
            "totals": {},
            "coverage": {},
            "medals": {},
            "pairKills": 0,
            "pairDeaths": 0,
            "pairMatches": 0,
        }
        for sign, row in [(-1, prior), (1, current)]:
            if not row:
                continue
            for key, value in row["metrics"].items():
                total["totals"][key] = total["totals"].get(key, 0) + sign * value
                total["coverage"][key] = total["coverage"].get(key, 0) + sign
            for key, value in row["medals"].items():
                total["medals"][key] = total["medals"].get(key, 0) + sign * value
            if row["pair"] is not None:
                total["pairKills"] += sign * row["pair"][0]
                total["pairDeaths"] += sign * row["pair"][1]
                total["pairMatches"] += sign
        total["computedAt"] = self.now()
        self.store.transact(
            [
                ("put" if current else "delete", cpk, mid, current),
                ("put", tpk, pid, total),
            ]
        )

    def _calculation_rows(self, pid, scope, cache):
        rows = [v for _, v in self.store.query('CONTRIB#'+self.guild+'#'+pid+'#'+scope)]
        enriched = []
        for row in rows:
            if 'outcome' in row and 'relationships' in row:
                enriched.append(row); continue
            mid = row.get('id')
            if mid and mid not in cache:
                record = self.store.get('MATCHES#'+self.guild, mid)
                outcomes, roster = {}, {}
                if record:
                    match = record['match']
                    when = timestamp(match.get('endedAt')) if match.get('clockStatus') == 'verified' and match.get('endedAt') else record['receivedAt']
                    for participant in match['participants']:
                        key = self._projection_key(participant, when, mid, match.get('scope', 'community'))
                        if key:
                            outcomes[key] = None if key in outcomes else player_outcome(match, participant)
                            roster[key] = None if key in roster else participant
                cache[mid] = {'outcomes':outcomes, 'relationships':match_relationships(record['match'], roster) if record else {}}
            evidence = cache.get(mid, {})
            enriched.append({**row, 'outcome': row.get('outcome', evidence.get('outcomes', {}).get(pid)),
                             'relationships':row.get('relationships', evidence.get('relationships', {}).get(pid, {}))})
        return enriched

    def _profile_derived(self, contributions, people_cache=None):
        people_cache = {} if people_cache is None else people_cache
        people = {}
        for peer in {pid for row in contributions for pid in row.get('relationships', {})}:
            if peer not in people_cache:
                person = self.store.get('PLAYERS#'+self.guild, peer)
                people_cache[peer] = {'displayName':profile_name(person), **self._identity_fields(person)} if person and not match_only(profile_name(person)) else None
            if people_cache[peer]:
                people[peer] = people_cache[peer]
        views = profile_views(contributions)
        for key, segment in views['segments'].items():
            segment['relationships'] = relationship_summary([row for row in contributions if playlist(row) == key], people)
        from .weapons import summarize as weapon_summary
        return {'ratios':paired_totals(contributions), **views, 'weaponStats':weapon_summary(contributions),
                'relationships':relationship_summary(contributions, people)}

    def _weapon_matches(self, matches, scope, player_id=None):
        """Batch-read at most ten public match projections, never private archives.

        Keep weapon arrays out of repeated per-profile recent-history copies.
        Also makes a weapon-only historical refresh visible without rebuilding boards.
        """
        from .weapons import public_match
        key='MODEMATCHES#'+self.guild+'#'+scope
        documents=self.store.get_many([(key,m['id']) for m in matches[:10]])
        result=[]
        for match in matches[:10]:
            value=json.loads(canonical(match));record=documents.get((key,match['id'])) or {}
            def attach(target, pid=None):
                candidates=[p for p in record.get('players',[]) if (p.get('playerId')==pid if pid else
                    p.get('displayName')==target.get('displayName') and p.get('teamIndex')==target.get('teamIndex'))]
                if len(candidates)==1 and isinstance(candidates[0].get('weaponStats'),list):
                    target['weaponStats']=public_match(candidates[0]['weaponStats'])
            if player_id:attach(value,player_id)
            else:
                for p in value.get('players',[]):attach(p,p.get('playerId'))
            result.append(value)
        return result

    def refresh_player_ratios(self, scope='community', after='', limit=20, apply=False, backup=None, calculations=None):
        """Bounded projection-only refresh; observations, totals and identities stay intact."""
        self.available()
        require(scope == 'community' or scope in dict(self.store.query('PUBLICMODES#'+self.guild)) or (scope.startswith('season#') and '~' not in scope), 'Invalid profile scope.')
        require(type(limit) is int and 1 <= limit <= 20, 'Invalid refresh batch size.')
        require(not apply or callable(backup), 'A profile backup callback is required.')
        require(calculations is None or isinstance(calculations, (list, tuple)) and bool(calculations) and all(key in CALCULATED for key in calculations), 'Invalid calculation selection.')
        changed, cache, people_cache = [], {}, {}
        with self.store.lock(self.guild) if apply else nullcontext():
            self.available()
            rows, cursor = self.store.query_page('TOTALS#'+self.guild+'#'+scope, after, limit)
            for pid, _ in rows:
                pk = 'PUBLICPLAYER#'+self.guild+'#'+pid
                old = self.store.get(pk, scope)
                if not old or match_only(old['displayName']):
                    continue
                contributions = (self._calculation_rows(pid, scope, cache) if not calculations or 'winRate' in calculations
                    else [v for _, v in self.store.query('CONTRIB#'+self.guild+'#'+pid+'#'+scope)])
                derived = ({'ratios': paired_totals(contributions), **profile_views(contributions)} if calculations else self._profile_derived(contributions, people_cache))
                if calculations:
                    merge = lambda prior, current: {**{k:v for k,v in prior.items() if k in CALCULATED}, **{k:current[k] for k in calculations}}
                    derived = {'ratios': merge(old.get('ratios', {}), derived['ratios']),
                        'segments': {key: {**segment, 'ratios': merge(segment.get('ratios', {}), derived['segments'][key]['ratios'])}
                                     for key, segment in old.get('segments', {}).items() if key in derived['segments']}}
                if all(old.get(key) == value for key, value in derived.items()):
                    continue
                changed.append(pid)
                if apply:
                    backup(pid, scope, old)
                    self.store.put(pk, scope, {**old, **derived,
                        'dataRevision':digest([old.get('dataRevision'),derived])[:20], 'computedAt':self.now()})
        return {'apply':apply,'scope':scope,'visited':len(rows),'changed':len(changed),'nextCursor':cursor}

    def refresh_calculated_board(self, scope, apply=False, backup=None):
        """Replace only calculated board snapshots; preserve raw rows and match history."""
        self.available()
        require(not apply or callable(backup), 'A projection backup callback is required.')
        with self.store.lock(self.guild) if apply else nullcontext():
            self.available()
            ref = self.store.get('PUBLICMODES#'+self.guild, scope)
            require(ref, 'No data for this scope.', 404)
            old = json.loads(self.store.read_archive(ref['path']))
            profiles = [self.store.get('PUBLICPLAYER#'+self.guild+'#'+pid, scope) for pid, _ in self.store.query('TOTALS#'+self.guild+'#'+scope)]
            boards = calculated_boards([p for p in profiles if p and not match_only(p['displayName'])])
            changed = any(old['leaderboards'].get(k) != v for k, v in boards.items())
            if changed and apply:
                backup(scope, ref, old)
                updated = {**old, 'leaderboards': {**{k:v for k,v in old['leaderboards'].items() if not k.startswith('calculated.')}, **boards}, 'computedAt': self.now()}
                updated['dataRevision'] = digest(updated['leaderboards'])[:20]
                path = 'projections/'+self.guild+'/'+digest(updated)+'.json'
                self.store.archive(path, canonical(updated))
                self.store.put('PUBLICMODES#'+self.guild, scope, {**ref, 'path':path, 'dataRevision':updated['dataRevision'], 'computedAt':updated['computedAt']})
            return {'scope':scope, 'apply':apply, 'changed':changed, 'boards':len(boards)}

    def _publish(self, scope, players, cache=None, people_cache=None):
        totals = []
        source_totals = self.store.query("TOTALS#" + self.guild + "#" + scope)
        profile_key = "PLAYERS#" + self.guild
        profiles = self.store.get_many([(profile_key, pid) for pid, _ in source_totals])
        for pid, t in source_totals:
            profile = profiles.get((profile_key, pid))
            if not profile:
                continue
            t = {**t, "displayName": profile_name(profile), **self._identity_fields(profile)}
            if t["coverage"].get("matches", 0) > 0:
                totals.append(t)
        all_totals = totals
        totals = [t for t in totals if not match_only(t['displayName'])]
        revision = digest(totals)[:20]
        computed = self.now()
        cache = {} if cache is None else cache
        people_cache = {} if people_cache is None else people_cache
        people_cache.update({
            pid: ({"displayName": profile_name(profile), **self._identity_fields(profile)}
                  if profile and not match_only(profile_name(profile)) else None)
            for (_, pid), profile in profiles.items()
        })
        for pid in sorted(players):
            t = next((x for x in totals if x["playerId"] == pid), None)
            profile = profiles.get((profile_key, pid))
            if not profile or match_only(profile_name(profile)):
                self.store.delete('PUBLICPLAYER#'+self.guild+'#'+pid, scope)
                continue
            contributions = self._calculation_rows(pid, scope, cache)
            derived = self._profile_derived(contributions, people_cache)
            recent = sorted(
                contributions,
                key=lambda v: (v["sortTime"], v["id"]),
                reverse=True,
            )[:10]
            self.store.put(
                "PUBLICPLAYER#" + self.guild + "#" + pid,
                scope,
                {
                    "playerId": pid,
                    "displayName": profile_name(profile),
                    **self._identity_fields(profile),
                    "totals": t or {"totals": {}, "coverage": {}},
                    **derived,
                    "recent": [public_recent(row) for row in recent],
                    "dataRevision": digest([revision, derived])[:20],
                    "computedAt": computed,
                },
            )
        boards = {}
        for metric in METRICS:
            rows = sorted(
                (
                    {
                        "playerId": x["playerId"],
                        "displayName": x["displayName"],
                        **self._identity_fields(x),
                        "value": x["totals"].get(metric),
                        "coveredMatches": x["coverage"].get(metric, 0),
                        "eligibleMatches": x["coverage"].get("matches", 0),
                    }
                    for x in totals
                    if x["coverage"].get(metric, 0) > 0
                ),
                key=lambda x: (-x["value"], x["playerId"]),
            )
            previous = None
            rank = 0
            for i, row in enumerate(rows):
                if previous != row["value"]:
                    rank = i + 1
                row["rank"] = rank
                previous = row["value"]
            boards[metric] = rows
        public_profiles = self.store.get_many([('PUBLICPLAYER#'+self.guild+'#'+row['playerId'], scope) for row in totals])
        boards.update(calculated_boards([p for p in public_profiles.values() if p]))
        revision = digest([totals, boards])[:20]
        recent = sorted(
            (v for _, v in self.store.query("MODEMATCHES#" + self.guild + "#" + scope)),
            key=lambda v: (v["sortTime"], v["id"]),
            reverse=True,
        )[:10]
        document = {
            "scope": scope,
            "leaderboards": boards,
            "recent": recent,
            "dataRevision": revision,
            "computedAt": computed,
        }
        if scope == "community":
            medals = []
            for code in sorted({code for row in all_totals for code, count in row.get("medals", {}).items() if count > 0}):
                leaders = sorted(
                    ({"playerId": row["playerId"], "displayName": row["displayName"], **self._identity_fields(row), "value": row["medals"][code]}
                     for row in totals if row.get("medals", {}).get(code, 0) > 0),
                    key=lambda row: (-row["value"], row["playerId"]),
                )
                previous, rank = None, 0
                for index, row in enumerate(leaders):
                    if row["value"] != previous:
                        rank = index + 1
                    row["rank"], previous = rank, row["value"]
                medals.append({"key": code, "count": sum(row.get('medals', {}).get(code, 0) for row in all_totals),
                               "playerCount": len(leaders), "leaders": leaders[:10]})
            document["medals"] = medals
        # Immutable complete-board snapshot; only its active pointer is public metadata.
        path = "projections/" + self.guild + "/" + digest(document) + ".json"
        self.store.archive(path, canonical(document))
        self.store.put(
            "PUBLICMODES#" + self.guild,
            scope,
            {
                "scope": scope,
                "path": path,
                "dataRevision": revision,
                "computedAt": computed,
                "hasMatches": bool(recent or any(boards.values())),
                **({"modeLabel": recent[0]["modeLabel"]} if "~" in scope and recent else {}),
            },
        )
        self.store.put(
            "PUBLICSEARCH#" + self.guild,
            scope,
            {
                "players": [
                    {"playerId": x["playerId"], "displayName": x["displayName"], **self._identity_fields(x)}
                    for x in totals if not match_only(x['displayName'])
                ]
            },
        )

    def submit_admin(self, body, actor, request_id):
        self.available()
        identifier(request_id)
        require(
            isinstance(body, dict)
            and set(body)
            <= {
                "action",
                "discordId",
                "gameName",
                "effectiveFrom",
                "effectiveTo",
                "reason",
                "displayName",
                "matchId",
                "participantId",
            },
            "Invalid admin request.",
        )
        require(
            body.get("action") in ("link", "alias-add", "alias-remove", "resolve"),
            "Unknown admin action.",
        )
        require(
            isinstance(body.get("discordId"), str)
            and body["discordId"].isdigit()
            and 5 <= len(body["discordId"]) <= 24,
            "Invalid Discord ID.",
        )
        if body["action"] == "resolve":
            identifier(body.get("matchId"))
            identifier(body.get("participantId"))
        else:
            name_key(body.get("gameName"))
        label(body.get("reason", "Admin command"), 240)
        if "displayName" in body:
            label(body["displayName"])
        for key in ("effectiveFrom", "effectiveTo"):
            if body.get(key):
                timestamp(body[key])
        require(
            not (body.get("effectiveFrom") and body.get("effectiveTo"))
            or timestamp(body["effectiveFrom"]) < timestamp(body["effectiveTo"]),
            "Invalid alias interval.",
        )
        job = {
            "id": request_id,
            "actor": actor,
            "request": body,
            "status": "received",
            "createdAt": self.now(),
        }
        self.store.put("JOBS#" + self.guild, request_id, job, absent=True)
        existing = self.store.get("JOBS#" + self.guild, request_id)
        require(
            existing["actor"] == actor and existing["request"] == body,
            "Admin request identity conflict.",
            409,
        )
        if existing["status"] in ("received", "processing"):
            self.store.put(
                "PENDING#" + self.guild, request_id, {"kind": "admin", "id": request_id}
            )
            self.enqueue({"kind": "admin", "id": request_id})
        return {"jobId": request_id, "status": existing["status"]}

    def _admin(self, jid):
        pk = "JOBS#" + self.guild
        job = self.store.get(pk, identifier(jid))
        require(job is not None, "Job missing.", 404)
        if job["status"] in ("published", "rejected"):
            self.store.delete("PENDING#" + self.guild, jid)
            return job
        body = job["request"]
        discord = body["discordId"]
        pid = digest([self.guild, discord])[:32]
        if body["action"] == "resolve":
            record = self.store.get("MATCHES#" + self.guild, body["matchId"])
            require(
                record
                and any(
                    p["id"] == body["participantId"]
                    for p in record["match"]["participants"]
                ),
                "Participant not found.",
                404,
            )
            require(
                self.store.get("PLAYERS#" + self.guild, pid),
                "Link the Discord player first.",
                404,
            )
            self.store.put("REBUILD#" + self.guild, jid, {"pending": True})
            self.store.put(
                "RESOLVE#" + self.guild + "#" + body["matchId"],
                body["participantId"],
                {"playerId": pid, "auditId": jid},
            )
            self._index(body["matchId"], record["match"], record["receivedAt"])
            job["affectedMatches"] = 1
        else:
            names = {name_key(v) for v in alias_names(body["gameName"])}
            if not job.get("aliasApplied"):
                operations = alias_operations(self, body, pid, jid, job["createdAt"])
                require(
                    len(operations) <= 95,
                    "Alias operation exceeds its bounded transaction; narrow the effective interval.",
                )
                job["aliasApplied"] = True
                operations.extend(
                    [
                        ("put", pk, jid, job),
                        ("put", "REBUILD#" + self.guild, jid, {"pending": True}),
                    ]
                )
                self.store.transact(operations)
            self.store.put("REBUILD#" + self.guild, jid, {"pending": True})
            affected = sorted(
                {
                    mid: v
                    for name in names
                    for mid, v in self.store.query(
                        "NAMES#" + self.guild + "#" + digest(name)
                    )
                    if mid > job.get("cursor", "")
                }.items()
            )
            batch = affected[:8]
            for mid, _ in batch:
                record = self.store.get("MATCHES#" + self.guild, mid)
                if record:
                    self._index(mid, record["match"], record["receivedAt"])
            job["affectedMatches"] = job.get("affectedMatches", 0) + len(batch)
            if len(affected) > len(batch):
                job["cursor"] = batch[-1][0]
                job["status"] = "received"
                self.store.put(pk, jid, job)
                self.enqueue({"kind": "admin", "id": jid})
                return job
        self.store.delete("REBUILD#" + self.guild, jid)
        if not self.store.query("REBUILD#" + self.guild):
            self._publish_dirty()
        self.store.put(
            "AUDIT#" + self.guild,
            jid,
            {"actor": job["actor"], "request": body, "createdAt": job["createdAt"]},
        )
        job.update(status="published", processedAt=self.now())
        self.store.put(pk, jid, job)
        self.store.delete("PENDING#" + self.guild, jid)
        return job

    def public(self, path, query=None):
        self.available()
        q = query or {}
        scope = q.get("scope", "community")
        require(scope == "community" or re_match_scope(scope), "Invalid scope.")
        if path == "seasons":
            return self.seasons()
        if path == "medals":
            require(not q, "Medals are all-time community totals and have no filters.")
            ref = self.store.get("PUBLICMODES#" + self.guild, "community")
            if not ref:
                return {"medals": [], "scope": "community", "period": "all_time", "computedAt": None, "dataRevision": None}
            doc = json.loads(self.store.read_archive(ref["path"]))
            return {"medals": doc.get("medals", []), "scope": "community", "period": "all_time",
                    "computedAt": doc["computedAt"], "dataRevision": doc["dataRevision"]}
        if q.get("season"):
            require(scope == "community" and q["season"] in {s["id"] for s in self.seasons()["seasons"]}, "Unknown season.")
            scope = "season#" + q["season"]
        if path == "metrics":
            modes = self.store.query("PUBLICMODES#" + self.guild)
            known = set()
            for key, v in modes:
                if key == scope or key.startswith(scope + "~"):
                    doc = json.loads(self.store.read_archive(v["path"]))
                    known.update(k for k, rows in doc["leaderboards"].items() if rows)
            return {
                "metrics": [
                    {"key": k, "label": v[0], "unit": v[1], "available": k in known}
                    for k, v in {**METRICS, **{'calculated.'+key:definition[:2] for key,definition in CALCULATED.items()}}.items()
                ]
            }
        if path == "modes":
            return {
                "modes": [
                    {
                        "id": key,
                        "mode": key.split("~")[1],
                        "modeLabel": metadata.get("modeLabel") or MODE_LABELS.get(
                            key.split("~")[1], key.split("~")[1]
                        ),
                        "rulesScope": key.split("~")[2],
                    }
                    for key, metadata in self.store.query("PUBLICMODES#" + self.guild)
                    if key.startswith(scope + "~") and metadata.get("hasMatches", True)
                ]
            }
        if path == "players":
            prefix = q.get("prefix", "").strip().casefold()
            require(len(prefix) <= 128, "Search too long.")
            record = self.store.get("PUBLICSEARCH#" + self.guild, scope) or {
                "players": []
            }
            return {
                "players": [
                    p
                    for p in record["players"]
                    if not match_only(p['displayName']) and p["displayName"].casefold().startswith(prefix)
                ][:100]
            }
        if path == "tournaments":
            return {
                "tournaments": [
                    {"id": v["id"], "title": v["title"], "date": v.get("date")}
                    for _, v in self.store.query("EVENTS#" + self.guild)
                ]
            }
        parts = path.split("/")
        if len(parts) in (2, 3) and parts[0] == "players":
            identifier(parts[1])
            p = self.store.get("PUBLICPLAYER#" + self.guild + "#" + parts[1], scope)
            private = self.store.get('PLAYERS#'+self.guild,parts[1])
            require(p and not match_only(profile_name(private or p)), "Player not found.", 404)
            if len(parts) == 3:
                require(parts[2] == "matches", "Not found.", 404)
                selected=q.get('playlist','global')
                require(selected in ('global','arena','arena_royale'),'Unknown player playlist.')
                recent=p['recent'] if selected=='global' else p.get('segments',{}).get(selected,{}).get('recent',[])
                return {
                    "matches": self._weapon_matches(recent,scope,parts[1]),
                    "dataRevision": p["dataRevision"],
                    "computedAt": p["computedAt"],
                }
            return {k: v for k, v in p.items() if k != "recent"}
        if (
            path in ("leaderboards", "matches")
            or len(parts) == 3
            and parts[0] == "modes"
            and parts[2] == "matches"
        ):
            mode = q.get("mode") if path in ("leaderboards", "matches") else parts[1]
            if path == "matches":
                require(set(q) <= {"season", "mode"}, "Recent history has no pagination or arbitrary filters.")
            mode_scope = (
                scope
                if not mode or mode == "all"
                else (
                    mode
                    if mode.startswith(scope + "~")
                    else scope
                    + "~"
                    + identifier(mode)
                    + "~"
                    + identifier(q.get("rules", "unknown"))
                )
            )
            ref = self.store.get("PUBLICMODES#" + self.guild, mode_scope)
            if not ref and path == "matches":
                return {"matches": [], "computedAt": None, "dataRevision": None}
            require(ref, "No data for this scope.", 404)
            doc = json.loads(self.store.read_archive(ref["path"]))
            if path != "leaderboards":
                return {
                    "matches": self._weapon_matches(doc["recent"],mode_scope),
                    "computedAt": doc["computedAt"],
                    "dataRevision": doc["dataRevision"],
                }
            metric = q.get("metric", "medals.total")
            require(metric in METRICS or metric in {'calculated.'+key for key in CALCULATED}, "Unknown metric.")
            require(
                set(q) <= {"scope", "season", "mode", "rules", "metric", "cursor", "limit"},
                "Unsupported leaderboard filter.",
            )
            try:
                limit = int(q.get("limit", "25"))
                offset = 0
                if q.get("cursor"):
                    cursor = json.loads(
                        base64.urlsafe_b64decode(
                            q["cursor"] + "=" * (-len(q["cursor"]) % 4)
                        )
                    )
                    require(
                        cursor["scope"] == mode_scope and cursor["metric"] == metric,
                        "Cursor belongs to different filters.",
                    )
                    require(
                        cursor["revision"] == doc["dataRevision"],
                        "Rankings changed; refresh to start again.",
                        409,
                    )
                    offset = cursor["offset"]
                    require(type(offset) is int, "Invalid cursor.")
            except (ValueError, KeyError, TypeError):
                raise Problem(400, "Invalid page.") from None
            require(0 <= offset <= 100000 and 1 <= limit <= 100, "Invalid page.")
            rows = doc["leaderboards"].get(metric, [])
            return {
                "rows": rows[offset : offset + limit],
                "nextCursor": (
                    base64.urlsafe_b64encode(
                        canonical(
                            {
                                "offset": offset + limit,
                                "scope": mode_scope,
                                "metric": metric,
                                "revision": doc["dataRevision"],
                            }
                        )
                    )
                    .decode()
                    .rstrip("=")
                    if offset + limit < len(rows)
                    else None
                ),
                "available": bool(rows),
                "metric": metric,
                "computedAt": doc["computedAt"],
                "dataRevision": doc["dataRevision"],
            }
        if len(parts) == 2 and parts[0] == "tournaments":
            event = self.store.get("EVENTS#" + self.guild, identifier(parts[1]))
            require(event, "Event not found.", 404)
            return {
                k: v
                for k, v in event.items()
                if k in ("id", "title", "date", "videos", "scope")
            }
        raise Problem(404, "Not found.")


def re_match_scope(value):
    import re

    return isinstance(value, str) and re.fullmatch(
        r"tournament#[a-zA-Z0-9_-]{1,80}", value
    )

"""HTTP API and signed, guild-only Discord command endpoint."""

import base64
import json
import time
from .model import MAX_BODY, Problem, canonical, identifier, require


def reply(status, body, cache=False):
    return {
        "statusCode": status,
        "headers": {
            "Content-Type": "application/json; charset=utf-8",
            "Cache-Control": "public, max-age=30" if cache else "no-store",
            "X-Content-Type-Options": "nosniff",
        },
        "body": canonical(body).decode(),
    }


class Api:
    def __init__(self, service, auth, public_key="", clock=time.time):
        self.service, self.auth, self.public_key, self.clock = (
            service,
            auth,
            public_key,
            clock,
        )

    def handle(self, event):
        try:
            path = __import__("urllib.parse", fromlist=["unquote"]).unquote(
                event.get("rawPath", "")
            )
            method = event.get("requestContext", {}).get("http", {}).get("method", "")
            headers = {k.lower(): v for k, v in event.get("headers", {}).items()}
            if method == "OPTIONS":
                # The HTTP API adds its explicitly configured CORS headers, but
                # its $default integration still needs a successful status.
                return {
                    "statusCode": 204,
                    "headers": {"Cache-Control": "no-store"},
                    "body": "",
                }
            if method == "GET" and path == "/health":
                return reply(
                    200,
                    {
                        "service": "SplitStats",
                        "schemaVersions": [1],
                        "scoreboardProfiles": ["ue4ss-postgame-v1"],
                        "seasonSupport": True,
                        "enabled": self.service.enabled and not self.service.paused(),
                    },
                )
            if method == "GET" and path.startswith("/v1/stats/admin/"):
                authorization = headers.get("authorization", "")
                self.auth.authenticate(authorization, admin=True)
                query = event.get("queryStringParameters") or {}
                if path == "/v1/stats/admin/me":
                    return reply(
                        200, self.auth.http(self.auth.identity + "/me", authorization)
                    )
                if path == "/v1/stats/admin/names":
                    from .admin import review

                    require(
                        set(query) <= {"after", "includeLinked", "status"},
                        "Invalid review filters.",
                    )
                    return reply(
                        200,
                        review(
                            self.service,
                            query.get("after", ""),
                            query.get("includeLinked") == "1",
                            query.get("status"),
                        ),
                    )
                if path == "/v1/stats/admin/members":
                    from .admin import member_directory
                    require(
                        set(query) <= {"after", "search", "status"}, "Invalid directory filters."
                    )
                    return reply(
                        200,
                        member_directory(self.service, self.auth,
                            query.get("after", ""), query.get("search", ""), query.get("status", "all")
                        ),
                    )
                if path.startswith("/v1/stats/admin/batches/"):
                    from .admin import batch_status

                    return reply(
                        200, batch_status(self.service, path.rsplit("/", 1)[-1])
                    )
                raise Problem(404, "Not found.")
            if method == "GET" and path.startswith("/v1/stats/receipts/"):
                actor = self.auth.authenticate(headers.get("authorization", ""))
                return reply(200, self.service.receipt(path.rsplit("/", 1)[-1], actor))
            if method == "GET" and path.startswith("/v1/stats/jobs/"):
                self.auth.authenticate(headers.get("authorization", ""), admin=True)
                job = self.service.store.get(
                    "JOBS#" + self.service.guild, identifier(path.rsplit("/", 1)[-1])
                )
                require(job, "Job not found.", 404)
                return reply(
                    200,
                    {
                        k: v
                        for k, v in job.items()
                        if k
                        in ("id", "status", "reason", "affectedMatches", "processedAt")
                    },
                )
            if method == "GET" and path.startswith("/v1/stats/"):
                query = event.get("queryStringParameters") or {}
                suffix = path[len("/v1/stats/") :]
                if suffix.endswith("/matches"):
                    allowed = {"season", "playlist"} if suffix.startswith("players/") else {"season"}
                    require(set(query) <= allowed, "Recent history has no pagination or arbitrary filters.")
                return reply(200, self.service.public(suffix, query), True)
            raw = event.get("body", "")
            require(
                isinstance(raw, str) and len(raw) <= MAX_BODY * 2,
                "Request too large.",
                413,
            )
            raw = (
                base64.b64decode(raw, validate=True)
                if event.get("isBase64Encoded")
                else raw.encode()
            )
            require(len(raw) <= MAX_BODY, "Request too large.", 413)
            if method == "POST" and path == "/v1/stats/discord/interactions":
                return self.interaction(raw, headers)
            if method == "POST" and path.startswith("/v1/stats/admin/auth/"):
                require(
                    headers.get("content-type", "").split(";")[0] == "application/json",
                    "Use application/json.",
                    415,
                )
                body = json.loads(raw)
                if path == "/v1/stats/admin/auth/start":
                    return reply(200, self.auth.start_login(body))
                if path == "/v1/stats/admin/auth/poll":
                    return reply(200, self.auth.poll_login(body))
                if path == "/v1/stats/admin/auth/logout":
                    return reply(
                        200, self.auth.logout(headers.get("authorization", ""))
                    )
                raise Problem(404, "Not found.")
            require(
                method == "POST"
                and path
                in (
                    "/v1/stats/observations",
                    "/v1/stats/admin/aliases",
                    "/v1/stats/admin/import",
                    "/v1/stats/admin/aliases/bulk",
                    "/v1/stats/admin/seasons",
                ),
                "Not found.",
                404,
            )
            require(
                headers.get("content-type", "").split(";")[0] == "application/json",
                "Use application/json.",
                415,
            )
            body = json.loads(raw)
            actor = self.auth.authenticate(
                headers.get("authorization", ""),
                admin=path.startswith("/v1/stats/admin/"),
            )
            if path.endswith("/admin/seasons"):
                return reply(200, self.service.start_season(body, actor))
            if path.endswith("/aliases/bulk"):
                from .admin import prepare_links, bulk

                links = prepare_links(body, self.auth)
                preview = body.get("dryRun", False)
                result = bulk(
                    self.service,
                    links,
                    actor,
                    headers.get("idempotency-key", ""),
                    preview,
                )
                return reply(200 if preview else 202, result)
            if path.endswith(("/observations", "/import")):
                require(
                    headers.get("idempotency-key") == body.get("observationId"),
                    "Idempotency-Key must match observationId.",
                )
                result = self.service.receive(
                    body, actor, importer=path.endswith("/import")
                )
            else:
                result = self.service.submit_admin(
                    body, actor, headers.get("idempotency-key", "")
                )
            return reply(202, result)
        except Problem as error:
            return reply(error.status, {"error": str(error)})
        except (ValueError, TypeError, KeyError, UnicodeError):
            return reply(400, {"error": "Invalid request."})
        except Exception:
            # No exception repr/body/header may contain credentials or private player data.
            return reply(503, {"error": "Statistics service unavailable."})

    def interaction(self, raw, headers):
        from .interactions import signed_value

        value = signed_value(raw, headers, self.public_key, self.clock)
        if value.get("type") == 1:
            return reply(200, {"type": 1})
        require(
            value.get("type") == 2 and value.get("guild_id") == self.service.guild,
            "Guild command required.",
            403,
        )
        member = value.get("member", {})
        actor = member.get("user", {}).get("id")
        require(
            actor in self.auth.admin_ids
            or bool(self.auth.admin_roles.intersection(member.get("roles", []))),
            "Stats administrator role required.",
            403,
        )
        data = value.get("data", {})
        require(data.get("name") == "stats", "Unknown command.")
        options = data.get("options", [])
        require(len(options) == 1, "Choose a stats subcommand.")
        command = options[0]
        args = {v["name"]: v["value"] for v in command.get("options", [])}
        if command["name"] == "aliases":
            identifier(args.get("member"))
            pid = (
                __import__("hashlib")
                .sha256(canonical([self.service.guild, args["member"]]))
                .hexdigest()[:32]
            )
            # Member lookup is deliberately private and never exposed on public profiles.
            profile = self.service.store.get("PLAYERS#" + self.service.guild, pid)
            aliases = [
                v
                for _, v in self.service.store.query(
                    "PLAYERALIASES#" + self.service.guild + "#" + pid
                )
            ]
            content = (
                "\n".join(
                    v["spelling"]
                    + " · "
                    + (v.get("from") or "all retained history")
                    + " to "
                    + (v.get("to") or "present")
                    for v in aliases[:20]
                )
                if profile and aliases
                else "No linked aliases."
            )
        elif command["name"] == "job":
            job = self.service.store.get(
                "JOBS#" + self.service.guild, identifier(args.get("id"))
            )
            require(job, "Job not found.", 404)
            content = "Stats job " + job["id"] + ": " + job["status"]
        elif command["name"] == "unresolved":
            from .model import digest, name_key

            matches = self.service.store.query(
                "NAMES#"
                + self.service.guild
                + "#"
                + digest(name_key(args.get("game-name")))
            )
            lines = []
            for mid, _ in matches[-10:]:
                record = self.service.store.get("MATCHES#" + self.service.guild, mid)
                for participant in record["match"]["participants"]:
                    if (
                        name_key(participant["displayName"])
                        == name_key(args["game-name"])
                        and self.service._resolve(
                            participant, record["receivedAt"], mid
                        )
                        is None
                    ):
                        lines.append(mid + " / " + participant["id"])
            content = "\n".join(lines[:20]) or "No unresolved observations found."
        else:
            body = {
                "action": command["name"],
                "discordId": args.get("member"),
                "gameName": args.get("game-name"),
                "reason": args.get("reason", "Discord admin command"),
            }
            resolved = data.get("resolved", {})
            target = args.get("member")
            user = resolved.get("users", {}).get(target)
            if user:
                from .http import Authorizer

                body["displayName"] = Authorizer.member_summary(
                    {**resolved.get("members", {}).get(target, {}), "user": user}
                )["displayName"]
            if command["name"] == "resolve":
                body.pop("gameName", None)
                body["matchId"] = args.get("match")
                body["participantId"] = args.get("participant")
            if args.get("effective-from"):
                body["effectiveFrom"] = args["effective-from"]
            if args.get("effective-to"):
                body["effectiveTo"] = args["effective-to"]
            result = self.service.submit_admin(body, actor, value.get("id", ""))
            content = (
                "Stats job "
                + result["jobId"]
                + " accepted. Matching history is rebuilt automatically; ambiguous identities stay unresolved."
            )
        return reply(
            200,
            {
                "type": 4,
                "data": {
                    "flags": 64,
                    "content": content[:1900],
                    "allowed_mentions": {"parse": []},
                },
            },
        )

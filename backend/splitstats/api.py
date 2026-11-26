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
            if method == "GET" and path == "/health":
                return reply(
                    200,
                    {
                        "service": "SplitStats",
                        "schemaVersions": [1],
                        "enabled": self.service.enabled and not self.service.paused(),
                    },
                )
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
                    require(not query, "Recent history has no pagination or filters.")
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
            require(
                method == "POST"
                and path
                in (
                    "/v1/stats/observations",
                    "/v1/stats/admin/aliases",
                    "/v1/stats/admin/import",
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
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        from cryptography.exceptions import InvalidSignature

        stamp = headers.get("x-signature-timestamp", "")
        try:
            require(abs(self.clock() - int(stamp)) <= 300, "Expired interaction.", 401)
            Ed25519PublicKey.from_public_bytes(bytes.fromhex(self.public_key)).verify(
                bytes.fromhex(headers.get("x-signature-ed25519", "")),
                stamp.encode() + raw,
            )
        except (ValueError, InvalidSignature):
            raise Problem(401, "Invalid interaction signature.") from None
        value = json.loads(raw)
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

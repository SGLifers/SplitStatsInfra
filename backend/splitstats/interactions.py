"""Fast signed acknowledgements and queued, private Discord command replies."""

import base64
import json
import re
import time
import urllib.error
import urllib.request

from .api import reply
from .model import Problem, require


def signed_value(raw, headers, public_key, clock=time.time):
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    stamp = headers.get("x-signature-timestamp", "")
    try:
        require(abs(clock() - int(stamp)) <= 300, "Expired interaction.", 401)
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_key)).verify(
            bytes.fromhex(headers.get("x-signature-ed25519", "")),
            stamp.encode() + raw,
        )
    except (ValueError, InvalidSignature):
        raise Problem(401, "Invalid interaction signature.") from None
    value = json.loads(raw)
    require(isinstance(value, dict), "Invalid interaction.")
    return value


def accept(event, public_key, guild, admin_roles, admin_ids, enqueue, enabled=True):
    """No DynamoDB, identity lookup or command execution on the ACK path."""
    try:
        body = event.get("body", "")
        require(isinstance(body, str) and len(body) <= 90000, "Interaction too large.", 413)
        raw = base64.b64decode(body, validate=True) if event.get("isBase64Encoded") else body.encode()
        require(len(raw) <= 65536, "Interaction too large.", 413)
        headers = {k.lower(): v for k, v in event.get("headers", {}).items()}
        value = signed_value(raw, headers, public_key)
        if value.get("type") == 1:
            return reply(200, {"type": 1})
        require(enabled, "Statistics commands are disabled.", 503)
        require(value.get("type") == 2 and value.get("guild_id") == guild, "Guild command required.", 403)
        member = value.get("member", {})
        actor = member.get("user", {}).get("id")
        require(actor in admin_ids or bool(set(admin_roles).intersection(member.get("roles", []))), "Stats administrator role required.", 403)
        require(value.get("data", {}).get("name") == "stats", "Unknown command.")
        require(re.fullmatch(r"[0-9]{17,20}", value.get("application_id", "")) is not None, "Invalid application.")
        require(re.fullmatch(r"[A-Za-z0-9._-]{16,512}", value.get("token", "")) is not None, "Invalid interaction token.")
        forwarded = {
            "rawPath": "/v1/stats/discord/interactions",
            "requestContext": {"http": {"method": "POST"}},
            "headers": {k: headers[k] for k in ("x-signature-timestamp", "x-signature-ed25519")},
            "body": body,
            "isBase64Encoded": bool(event.get("isBase64Encoded")),
        }
        enqueue({"kind": "discord_interaction", "event": forwarded})
        return reply(200, {"type": 5, "data": {"flags": 64}})
    except Problem as error:
        return reply(error.status, {"error": str(error)})
    except (ValueError, TypeError, KeyError, UnicodeError):
        return reply(400, {"error": "Invalid interaction."})
    except Exception:
        return reply(503, {"error": "Statistics commands unavailable."})


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def deliver(event, api, open_url=None, clock=time.time):
    """Edit the already-acknowledged ephemeral reply; never log webhook tokens."""
    stamp = int(event["headers"]["x-signature-timestamp"])
    if clock() - stamp >= 14 * 60:
        return  # The Discord token is expiring; do not retry an undeliverable reply.
    response = api.handle(event)  # Rechecks the signature, guild, roles and durable request identity.
    body = json.loads(response["body"])
    if response["statusCode"] >= 500:
        raise RuntimeError("Statistics command needs retry.")
    if body.get("type") == 4:
        content = body["data"].get("content", "Command completed.")
    else:
        content = body.get("error", "Command could not be completed. Please try again.")
    raw = base64.b64decode(event["body"]) if event.get("isBase64Encoded") else event["body"].encode()
    value = json.loads(raw)
    app, token = value["application_id"], value["token"]
    require(re.fullmatch(r"[0-9]{17,20}", app) is not None, "Invalid application.")
    require(re.fullmatch(r"[A-Za-z0-9._-]{16,512}", token) is not None, "Invalid interaction token.")
    request = urllib.request.Request(
        f"https://discord.com/api/v10/webhooks/{app}/{token}/messages/@original",
        data=json.dumps({"content": str(content)[:2000], "allowed_mentions": {"parse": []}}).encode(),
        headers={"Content-Type": "application/json", "User-Agent": "DiscordBot (https://github.com/SGLifers/SplitStatsInfra, 1.0)"},
        method="PATCH",
    )
    try:
        with (open_url or urllib.request.build_opener(NoRedirect).open)(request, timeout=8) as result:
            result.read(4096)
    except urllib.error.HTTPError as error:
        code = error.code
        error.close()
        if code not in (401, 404):
            raise RuntimeError("Discord command reply needs retry.") from None
    except OSError:
        raise RuntimeError("Discord command reply needs retry.") from None

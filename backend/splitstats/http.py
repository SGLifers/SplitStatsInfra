"""Bounded HTTPS identity verification; no credentials or upstream bodies are logged."""

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from .model import Problem, require, label


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class Authorizer:
    def __init__(
        self,
        identity_url,
        guild,
        token_provider,
        host_roles=(),
        admin_roles=(),
        host_ids=(),
        admin_ids=(),
        http=None,
    ):
        u = urllib.parse.urlsplit(identity_url)
        require(
            u.scheme == "https"
            and u.hostname
            and not u.username
            and not u.query
            and not u.fragment
            and u.port in (None, 443),
            "Invalid identity endpoint.",
            503,
        )
        self.identity = identity_url.rstrip("/")
        self.guild = guild
        self.token = token_provider
        self.host_roles = set(host_roles)
        self.admin_roles = set(admin_roles)
        self.host_ids = set(host_ids)
        self.admin_ids = set(admin_ids)
        self.http = http or self._request

    def _request(self, url, authorization):
        request = urllib.request.Request(
            url,
            headers={
                "Authorization": authorization,
                "User-Agent": "SplitStatsInfra/1.0",
                "Accept": "application/json",
            },
        )
        try:
            with urllib.request.build_opener(NoRedirect).open(
                request, timeout=5
            ) as response:
                maximum = (
                    512 * 1024
                    if "/members?" in url or "/members/search?" in url
                    else 65536
                )
                raw = response.read(maximum + 1)
                require(len(raw) <= maximum, "Identity response too large.", 503)
                result = json.loads(raw)
                require(
                    isinstance(result, (dict, list)), "Invalid identity response.", 503
                )
                return result
        except urllib.error.HTTPError as error:
            raise Problem(
                401 if error.code == 401 else 403 if error.code in (403, 404) else 503,
                "Identity or membership verification failed.",
            ) from None
        except (OSError, ValueError):
            raise Problem(503, "Identity verification unavailable.") from None

    def member(self, discord):
        require(
            isinstance(discord, str) and discord.isdigit(), "No Discord identity.", 401
        )
        member = self.http(
            f"https://discord.com/api/v10/guilds/{self.guild}/members/{discord}",
            "Bot " + self.token(),
        )
        require(
            member.get("user", {}).get("id") == discord and not member.get("pending"),
            "Guild membership required.",
            403,
        )
        return member

    def authenticate(self, authorization, admin=False):
        require(
            isinstance(authorization, str)
            and re.fullmatch(r"Bearer [A-Za-z0-9_-]{32,512}", authorization),
            "Sign in with Discord.",
            401,
        )
        profile = self.http(self.identity + "/me", authorization)
        discord = profile.get("discordId")
        member = self.member(discord)
        roles = self.admin_roles if admin else self.host_roles | self.admin_roles
        allowed = self.admin_ids if admin else self.host_ids | self.admin_ids
        require(
            discord in allowed or bool(roles.intersection(member.get("roles", []))),
            "Required Discord role missing.",
            403,
        )
        return discord

    @staticmethod
    def member_summary(member):
        user = member.get("user", {})
        display = "Discord member"
        for candidate in (
            member.get("nick"),
            user.get("global_name"),
            user.get("username"),
        ):
            try:
                display = label(candidate)
                break
            except Problem:
                continue
        return {
            "id": user["id"],
            "username": user.get("username", ""),
            "displayName": display,
        }

    def members(self, after="", search=""):
        require(
            not after or after.isdigit() and len(after) <= 24, "Invalid member cursor."
        )
        require(
            isinstance(search, str) and len(search) <= 100, "Invalid member search."
        )
        if search:
            path = "/members/search?" + urllib.parse.urlencode(
                {"query": search, "limit": 50}
            )
        else:
            path = "/members?" + urllib.parse.urlencode(
                {"limit": 50, **({"after": after} if after else {})}
            )
        values = self.http(
            "https://discord.com/api/v10/guilds/" + self.guild + path,
            "Bot " + self.token(),
        )
        require(isinstance(values, list), "Discord member directory unavailable.", 503)
        rows = [
            self.member_summary(m)
            for m in values
            if not m.get("user", {}).get("bot") and not m.get("pending")
        ]
        return {
            "members": rows,
            "nextCursor": (
                values[-1]["user"]["id"] if len(values) == 50 and not search else None
            ),
        }

    def _post_identity(self, path, body, authorization=None):
        request = urllib.request.Request(
            self.identity + path,
            data=json.dumps(body).encode(),
            method="POST",
            headers={
                "Content-Type": "application/json",
                "User-Agent": "SplitStatsInfra/1.0",
                **({"Authorization": authorization} if authorization else {}),
            },
        )
        try:
            with urllib.request.build_opener(NoRedirect).open(
                request, timeout=5
            ) as response:
                raw = response.read(65537)
                require(len(raw) <= 65536, "Identity response too large.", 503)
                return json.loads(raw)
        except urllib.error.HTTPError as error:
            raise Problem(
                error.code if error.code in (400, 401, 403, 429) else 503,
                "Discord sign-in could not be completed. Start sign-in again.",
            ) from None
        except (OSError, ValueError):
            raise Problem(503, "Discord sign-in unavailable.") from None

    def start_login(self, body):
        require(
            isinstance(body, dict)
            and set(body) == {"challenge"}
            and isinstance(body["challenge"], str)
            and re.fullmatch(r"[A-Za-z0-9_-]{43}", body["challenge"]),
            "Invalid sign-in challenge.",
        )
        return self._post_identity("/auth/start", body)

    def poll_login(self, body):
        require(
            isinstance(body, dict)
            and set(body) == {"requestId", "verifier"}
            and all(isinstance(body[k], str) for k in body)
            and re.fullmatch(r"[A-Za-z0-9_-]{43}", body["requestId"])
            and re.fullmatch(r"[A-Za-z0-9_-]{43,128}", body["verifier"]),
            "Invalid sign-in request.",
        )
        result = self._post_identity("/auth/poll", body)
        if result.get("status") == "ready":
            self.authenticate("Bearer " + result["token"], admin=True)
        return result

    def logout(self, authorization):
        require(
            isinstance(authorization, str)
            and re.fullmatch(r"Bearer [A-Za-z0-9_-]{32,512}", authorization),
            "Sign in with Discord.",
            401,
        )
        return self._post_identity("/auth/logout", {}, authorization)

"""Bounded HTTPS identity verification; no credentials or upstream bodies are logged."""

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from .model import Problem, require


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
                raw = response.read(65537)
                require(len(raw) <= 65536, "Identity response too large.", 503)
                result = json.loads(raw)
                require(isinstance(result, dict), "Invalid identity response.", 503)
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

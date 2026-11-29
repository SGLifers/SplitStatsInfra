"""Public profile naming policy; original observations and alias keys stay intact."""
import re
import unicodedata

INVITE_SUFFIX = re.compile(r'(?:\s*[-|–—]\s*|\s+)(?:https?://)?(?:www\.)?(?:discord\.gg/|discord(?:app)?\.com/invite/)\S+\s*$', re.IGNORECASE)
MATCH_ONLY = re.compile(r'(?:(?:ace|anonymous|player)\s+[0-9]+|unknown\s+player)', re.IGNORECASE)


def steam_display_name(value):
    value = value.strip()
    return INVITE_SUFFIX.sub('', value).strip() or value


def match_only(value):
    return isinstance(value, str) and bool(MATCH_ONLY.fullmatch(unicodedata.normalize('NFKC', steam_display_name(value))))


def profile_name(profile):
    profile = profile or {}
    value = profile.get('steamName') if profile.get('discordId') else None
    return steam_display_name(value) if value else profile.get('displayName', '')

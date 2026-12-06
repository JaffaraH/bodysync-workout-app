"""Classify a pasted link so the app knows what it can do with it.

Pure logic, no network: safe to unit test. Each link becomes a `Link` with a
`kind` and capability flags. Nothing here downloads media; the person's own
video file is the only thing we ever cut up (see experiments/segment_trial).

Kinds:
  youtube  - official player iframe: start/end/loop + speed work, so we can
             time-mark moves without touching the video file.
  pinterest- official embed widget: view only.
  instagram / facebook / tiktok - official embed (oEmbed): view only.
  image    - direct .gif/.png/.jpg/.webp link: can be saved as a move picture.
  page     - any other http(s) page (e.g. an exercise-library site): we only
             keep the link; pictures on it are added by the person.
  rejected - not http/https, has credentials, or points at a private address.
"""
from dataclasses import dataclass
from urllib.parse import urlparse, parse_qs
import ipaddress
import re

IMAGE_EXT = (".gif", ".png", ".jpg", ".jpeg", ".webp")
SHORT_HOSTS = {"youtu.be", "pin.it", "fb.watch", "vm.tiktok.com", "vt.tiktok.com"}  # need resolving to see the real page


@dataclass(frozen=True)
class Link:
    kind: str                 # see module docstring
    url: str                  # cleaned link ("" when rejected)
    video_id: str = ""        # youtube id when known
    start: int = 0            # youtube start second when the link carries one
    can_time_mark: bool = False   # we can play a start..end slice of it
    can_slow: bool = False        # we can change its speed
    can_embed: bool = False       # we can show it inside the app
    needs_resolve: bool = False   # short link: real address unknown until followed
    reason: str = ""          # plain-language message for the person


def _private_host(host: str) -> bool:
    """True for localhost, bare IPs in private/loopback/link-local ranges, and dotless names."""
    if host in ("localhost",) or host.endswith((".local", ".internal", ".localhost")):
        return True
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_unspecified
    except ValueError:
        return "." not in host  # "intranet", "router" ...


def _seconds(text: str) -> int:
    """'90', '90s', '1m30s' -> seconds; anything else -> 0."""
    m = re.fullmatch(r"(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s?)?", text or "")
    if not m or not any(m.groups()):
        return 0
    h, mi, s = (int(g or 0) for g in m.groups())
    return h * 3600 + mi * 60 + s


def _bad(reason: str) -> Link:
    return Link("rejected", "", reason=reason)


def classify(raw: str) -> Link:
    """Turn whatever was pasted into a Link. Never raises."""
    raw = (raw or "").strip()
    if not raw or len(raw) > 2000 or re.search(r"[\s\x00-\x1f]", raw):
        return _bad("That doesn't look like a single link.")
    if "://" not in raw:
        raw = "https://" + raw  # people paste "youtube.com/..." without the scheme
    try:
        u = urlparse(raw)
        host = (u.hostname or "").lower().rstrip(".")
    except ValueError:
        return _bad("That doesn't look like a link.")
    if u.scheme not in ("http", "https"):
        return _bad("Only web links (http or https) can be added.")
    if u.username or u.password:
        return _bad("Links with a password inside aren't accepted.")
    if not host or _private_host(host):
        return _bad("That address isn't a public website.")
    clean = f"https://{host}{u.path}" + (f"?{u.query}" if u.query else "")
    q = parse_qs(u.query)
    base = host[4:] if host.startswith("www.") else host
    base = base[2:] if base.startswith("m.") else base

    # YouTube: watch?v=, youtu.be/, shorts/, embed/
    yt_id = ""
    if base == "youtu.be":
        yt_id = u.path.strip("/").split("/")[0]
    elif base in ("youtube.com", "music.youtube.com", "youtube-nocookie.com"):
        parts = [p for p in u.path.split("/") if p]
        if parts[:1] in (["shorts"], ["embed"], ["live"]) and len(parts) > 1:
            yt_id = parts[1]
        elif parts[:1] == ["watch"]:
            yt_id = (q.get("v") or [""])[0]
    if yt_id:
        if not re.fullmatch(r"[A-Za-z0-9_-]{11}", yt_id):
            return _bad("That YouTube link is missing its video code.")
        start = _seconds((q.get("t") or q.get("start") or [""])[0])
        return Link("youtube", f"https://www.youtube.com/watch?v={yt_id}", yt_id, start,
                    can_time_mark=True, can_slow=True, can_embed=True)
    if base in ("youtube.com", "youtu.be"):
        return Link("page", clean, reason="That YouTube link isn't a single video (playlists and channels can't be cut up).")

    if base in ("pinterest.com", "pin.it") or base.endswith(".pinterest.com"):
        return Link("pinterest", clean, can_embed="/pin/" in u.path, needs_resolve=base == "pin.it",
                    reason="Pinterest videos can be shown but not sped up or cut here.")
    if base in ("instagram.com", "instagr.am"):
        return Link("instagram", clean, can_embed=bool(re.match(r"/(p|reel|reels|tv)/", u.path)),
                    reason="Instagram videos can be shown but not sped up or cut here.")
    if base in ("facebook.com", "fb.com", "fb.watch") or base.endswith(".facebook.com"):
        return Link("facebook", clean, can_embed=True, needs_resolve=base == "fb.watch",
                    reason="Facebook videos can be shown but not sped up or cut here.")
    if base.endswith("tiktok.com"):
        return Link("tiktok", clean, can_embed="/video/" in u.path, needs_resolve=host in SHORT_HOSTS,
                    reason="TikTok videos can be shown but not sped up or cut here.")

    if u.path.lower().endswith(IMAGE_EXT):
        return Link("image", clean, can_embed=True)
    return Link("page", clean, reason="Saved as a link. Add its pictures yourself with Add from pictures.")


# Sites whose videos we cannot play, loop or cut inside the app (they forbid it and their players cannot start mid-video).
# Saying so plainly beats importing a still picture that does not show the move.
NOT_SUPPORTED = {"pinterest": "Pinterest", "instagram": "Instagram", "facebook": "Facebook", "tiktok": "TikTok"}


def unsupported_message(kind):
    """The 'no' for a link we cannot turn into moves, with the way that does work. '' for anything we can handle."""
    site = NOT_SUPPORTED.get(kind)
    if not site:
        return ""
    return (f"{site} doesn't let other apps play or cut its videos, so I can't make moves from this link. "
            "What works: screen-record the video on your phone and upload that recording here (pick it at the top). "
            "Then you can cut out each move.")

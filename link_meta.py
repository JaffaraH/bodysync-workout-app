"""What a pasted link says about itself, from the public tags the sites publish for sharing (title, author, picture).

Used for the "link workout" path: YouTube, Pinterest, Instagram and Facebook do not allow apps to take their videos, so
we keep the link, show their own embedded player, and save only a title, a small thumbnail and (for YouTube) the part of
the video the person says is the workout. Nothing is downloaded from the video itself.

Every network call goes through page_import.fetch, which refuses non-public addresses and re-checks every redirect.
Short links (pin.it, fb.watch, youtu.be...) are followed only through hosts on SHORT_OK.
"""
import html
import json
import re
from urllib.parse import quote, urlparse

import page_import
import video_links

SHORT_OK = ("pin.it", "api.pinterest.com", "pinterest.com", "fb.watch", "facebook.com", "instagram.com", "youtu.be",
            "youtube.com", "vm.tiktok.com", "vt.tiktok.com", "tiktok.com")
MAX_META = 1_500_000   # bytes of a page we read for its tags (they are near the top)


def _host_ok(url):
    h = (urlparse(url).hostname or "").lower()
    return any(h == d or h.endswith("." + d) for d in SHORT_OK)


def canonical(url):
    """The clean address of a link: no tracking or invitation parameters, and nothing that identifies who shared it.
    Pinterest '/pin/123/sent/?invite_code=...&sender=...' -> '.../pin/123/'. YouTube keeps only ?v= (a playlist
    or index in the address means 'the video the person opened', not the whole list)."""
    k = video_links.classify(url)
    if k.kind == "youtube":
        return k.url
    if k.kind == "pinterest":
        m = re.search(r"/pin/(\d+)", k.url)
        return f"https://www.pinterest.com/pin/{m.group(1)}/" if m else k.url
    if k.kind in ("instagram", "facebook", "tiktok") and k.url:
        return k.url.split("?")[0]
    return k.url


def resolve(url, **kw):
    """Follow a short link (pin.it/..., fb.watch/...) to the real address, clean. Only known hosts are followed.
    A link that isn't short comes back cleaned. Raises ValueError with a plain message."""
    k = video_links.classify(url)
    if k.kind == "rejected":
        raise ValueError(k.reason)
    if not k.needs_resolve:
        return canonical(k.url)
    if not _host_ok(k.url):
        raise ValueError("That short link isn't from a site we can follow.")
    _, final = page_import.fetch(k.url, MAX_META, **kw)
    if not _host_ok(final):
        raise ValueError("That short link led somewhere we don't follow.")
    out = canonical(final)
    if video_links.classify(out).kind == "pinterest" and "/pin/" not in out:   # a removed pin lands on the home page
        raise ValueError("That Pinterest link doesn't open a pin any more. It may have been removed.")
    return out


def _og(page):
    """{'title', 'image', 'description'} from a page's og: tags."""
    out = {}
    for tag in re.findall(r"<meta\b[^>]*>", page[:MAX_META], re.I):
        key = re.search(r'(?:property|name)=["\']og:(title|image|description)["\']', tag, re.I)
        val = re.search(r'content=["\']([^"\']*)["\']', tag, re.I)
        if key and val and key.group(1).lower() not in out:
            out[key.group(1).lower()] = html.unescape(val.group(1)).strip()
    return out


def _clean_title(t):
    """Pinterest titles end in '| tag, tag, tag' and Instagram's start with 'Name on Instagram: "...': keep the useful part."""
    t = re.sub(r"\s*\|.*$", "", t or "")
    t = re.sub(r'^.*? on Instagram:\s*["“]?', "", t).rstrip('"”')
    t = re.sub(r"\s+", " ", t).strip()
    if t.lower() in ("pinterest", "instagram", "facebook", "tiktok", "youtube"):   # the site's own name says nothing
        return ""
    return t[:80]


def meta(url, **kw):
    """{'kind', 'url', 'title', 'author', 'thumb', 'text'} for a cleaned link. Missing parts are ''. Never raises: a site
    that won't tell us anything still gives a usable link (the person names it themselves)."""
    k = video_links.classify(url)
    out = {"kind": k.kind, "url": k.url, "title": "", "author": "", "thumb": "", "text": ""}
    try:
        if k.kind == "youtube":
            data = page_import.get("https://www.youtube.com/oembed?format=json&url=" + quote(k.url, safe=""), 100_000, **kw)
            j = json.loads(data)
            out.update(title=j.get("title", ""), author=j.get("author_name", ""),
                       thumb=f"https://i.ytimg.com/vi/{k.video_id}/hqdefault.jpg")
        elif k.kind in ("pinterest", "instagram", "facebook", "tiktok"):
            page = page_import.get(k.url, MAX_META, **kw).decode("utf-8", "replace")
            og = _og(page)
            out.update(title=_clean_title(og.get("title", "")), thumb=og.get("image", ""), text=og.get("description", "")[:600])
    except (ValueError, KeyError, json.JSONDecodeError):
        pass
    return out


def embed_url(kind, url):
    """The site's own embeddable player address for a cleaned link, or '' when it has none we can use."""
    if kind == "youtube":
        v = re.search(r"v=([\w-]{11})", url)
        return f"https://www.youtube-nocookie.com/embed/{v.group(1)}" if v else ""
    if kind == "instagram":
        m = re.search(r"instagram\.com/(reel|reels|p|tv)/([\w-]+)", url)
        return f"https://www.instagram.com/{'reel' if m.group(1) in ('reel', 'reels') else m.group(1)}/{m.group(2)}/embed" if m else ""
    if kind == "pinterest":
        m = re.search(r"/pin/(\d+)", url)
        return f"https://assets.pinterest.com/ext/embed.html?id={m.group(1)}" if m else ""
    return ""


def _int(x):
    """x as a non-negative whole number of seconds, or 0 when it isn't one."""
    try:
        return max(0, int(x))
    except (TypeError, ValueError, OverflowError):
        return 0


def player_src(link):
    """Embed address for a saved link-move {'kind', 'url', 'start', 'end'}.
    YouTube with a chosen part: ONLY that part, on a silent loop with no controls, like a GIF of the move: the person does it
    at their own pace and never watches the rest of the video. YouTube with no chosen part: the normal player."""
    src = embed_url(link.get("kind", ""), link.get("url", ""))
    if src and link.get("kind") == "youtube":
        start, end = _int(link.get("start")), _int(link.get("end"))   # saved data may be damaged: never crash a workout
        vid = src.rsplit("/", 1)[1]
        if end > start:
            return (src + f"?start={start}&end={end}&loop=1&playlist={vid}&autoplay=1&mute=1&controls=0&disablekb=1"
                    "&rel=0&playsinline=1&modestbranding=1&iv_load_policy=3")
        src += f"?start={start}&rel=0&playsinline=1&modestbranding=1"
    return src


def loop_html(link, height=220):
    """A tiny web page that plays ONLY the chosen part of a YouTube video, again and again, from its start.
    (YouTube's own loop=1 setting goes back to second 0 of the whole video, not to the chosen start, so the move never
    looped properly.) Uses YouTube's IFrame API and jumps back to `start` a moment before `end`. '' when there is no part
    to loop; the video id and times are cleaned first, so saved data can never put anything else on the page."""
    if (link or {}).get("kind") != "youtube":
        return ""
    src = embed_url("youtube", link.get("url", ""))
    start, end = _int(link.get("start")), _int(link.get("end"))
    vid = src.rsplit("/", 1)[1] if src else ""
    if end <= start or not re.fullmatch(r"[A-Za-z0-9_-]{6,20}", vid):
        return ""
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
html,body{{margin:0;height:100%;background:#000;overflow:hidden}}#p{{width:100%;height:100%}}</style></head><body>
<div id="p"></div><script src="https://www.youtube.com/iframe_api"></script><script>
var S={start},E={end},pl;
function onYouTubeIframeAPIReady(){{pl=new YT.Player('p',{{videoId:'{vid}',playerVars:{{start:S,end:E,autoplay:1,mute:1,controls:0,
disablekb:1,rel:0,playsinline:1,modestbranding:1,iv_load_policy:3}},events:{{onReady:function(e){{e.target.mute();e.target.playVideo();}},
onStateChange:function(e){{if(e.data===0){{pl.seekTo(S,true);pl.playVideo();}}}}}}}});
setInterval(function(){{if(pl&&pl.getCurrentTime&&pl.getPlayerState&&pl.getPlayerState()===1&&pl.getCurrentTime()>=E-0.3){{pl.seekTo(S,true);}}}},200);}}
</script></body></html>"""


# --- the workout part of a talking video ------------------------------------------------------------------
def seconds(text):
    """'1:05' -> 65, '1:02:03' -> 3723, '90' -> 90, '1m30s' -> 90. None when it isn't a time."""
    t = (text or "").strip().lower()
    m = re.fullmatch(r"(?:(\d+):)?(\d{1,2}):(\d{2})", t)
    if m:
        return int(m.group(1) or 0) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
    if re.fullmatch(r"\d+", t):
        return int(t)
    m = re.fullmatch(r"(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?", t)
    return int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + int(m.group(3) or 0) if m and t else None


def timestamps(text):
    """[(seconds, label)] from pasted lines like '0:45 Goblet squat' or 'Squat - 1:30' (a video description's chapter list),
    in time order. Lines with no time are ignored; a time with no words gets the label ''."""
    out = []
    for line in (text or "").splitlines():
        m = re.search(r"(?<![\d:])((?:\d{1,2}:)?\d{1,2}:\d{2})(?![\d:])", line)
        if m:
            label = re.sub(r"^[\s\-–—:|.)•]+|[\s\-–—:|.(•]+$", "", (line[:m.start()] + " " + line[m.end():]).strip())
            out.append((seconds(m.group(1)), label[:50]))
    return sorted(out)


# One time as people really type it: 1:30, 0:06, :10, ;21, : 32, :015, or bare seconds like 06 or 39 (minutes part optional).
_T = r"[:;]?\s*(?:(\d{1,2})[:;])?(?:(\d{1,2})[:;])?(\d{1,3})(?:\s*(?:s|secs?|seconds)\b)?"
_SEP = r"(?:-|–|—|→|->|~|to|until|till|thru|through)"
_RANGE = re.compile(rf"(?<![\d:;])({_T})\s*{_SEP}\s*({_T})(?!\d)", re.I)
_NOTE = re.compile(r"(is|are|was|and|or|but|then|next|also|another|ngl|good|bad|this|that|it|so|ok|okay|nice|later)\b", re.I)


def _t(m, g):
    """Seconds of one time from its three groups starting at g: (hours or minutes, minutes, seconds) as typed: 1:05 / 1:02:03."""
    x, y, z = m.group(g), m.group(g + 1), m.group(g + 2)
    if x is not None and y is not None:
        return int(x) * 3600 + int(y) * 60 + int(z)
    return int(x or 0) * 60 + int(z)


def ranges(text):
    """[(start, end, label)] from lines that give BOTH ends of a move, the way people write them, even sloppily:
    '4:33 - 4:35', '8:15-8:29 goblet squat', ':10-:14', '06 - 0:09', ';21-:24', and several on one line
    (':25 - :31 : 32-:35 :37-39'). An end that is not after the start is ignored; the result is in time order, at most 20.
    Words left on a line become the move's name unless they sound like a note ('is good enough next'): then the label is ''.
    Use this before `timestamps` (a range line would otherwise be read as one chapter start)."""
    out = []
    for line in (text or "").splitlines():
        found = list(_RANGE.finditer(line))
        rest = line
        for m in reversed(found):
            rest = rest[:m.start()] + " " + rest[m.end():]
        label = re.sub(r"^[\s\-–—:;|.)•*,]+|[\s\-–—:;|.(•*,]+$", "", re.sub(r"\s+", " ", rest).strip())
        label = "" if _NOTE.match(label) or len(found) > 1 else label[:50]   # one name can't belong to several ranges
        for m in found:
            a, b = _t(m, 2), _t(m, 6)
            if b > a and b <= 3 * 3600:
                out.append((a, b, label))
    return sorted(set(out))[:20]


def windows(marks, total=0):
    """Turn chapter marks into (start, end, label): each chapter runs until the next one starts (the last one to `total`
    if given, else for 60 s). Chapters named like talking ('intro', 'outro', 'warning'...) are dropped, so only the
    workout is left."""
    talk = re.compile(r"\b(intro|introduction|outro|welcome|sponsors?|ads?|subscribe|recap|summary|thanks?|disclaimer|warning|q&a)\b", re.I)
    out = []
    for i, (s, label) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else (total or s + 60)
        if end > s and not talk.search(label):
            out.append((s, end, label))
    return out


# --- a pasted transcript (YouTube: "..." > "Show transcript", select all, copy) ---------------------------------
# Talking videos: the speaker says the exercise's name just before / while showing it. We look for the names of real
# exercises (the app's library) in what was said. Many people say "squat" in passing, so a single common word is not
# enough: the whole name has to be spoken ("bulgarian split squat", "hip thrust"), or a distinctive word of it.
_TS_LINE = re.compile(r"^\s*((?:\d{1,2}:)?\d{1,2}:\d{2})\s*(.*)$")


def transcript_lines(text):
    """[(seconds, spoken text)] from a pasted transcript, in either shape YouTube gives: '0:04 hello' on one line, or the
    time alone on one line and the words on the next. Lines before the first time are ignored."""
    out, pending = [], None
    for line in (text or "").splitlines():
        m = _TS_LINE.match(line)
        if m:
            if pending is not None and pending[1]:
                out.append(pending)
            pending = (seconds(m.group(1)), m.group(2).strip())
        elif pending is not None and line.strip():
            pending = (pending[0], (pending[1] + " " + line.strip()).strip())
    if pending is not None and pending[1]:
        out.append(pending)
    return out


def looks_like_transcript(text):
    """True for many timed lines that read as sentences (a transcript), not a short list of 'time + exercise' lines."""
    lines = transcript_lines(text)
    if len(lines) < 8:
        return False
    return sum(len(t.split()) for _, t in lines) / len(lines) >= 4


def _norm_name(name):
    return " ".join(re.sub(r"[^a-z0-9 ]+", " ", (name or "").lower()).replace("-", " ").split())


def _stem(w):
    return w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w


_GEAR = {"barbell", "dumbbell", "cable", "band", "bands", "machine", "kettlebell", "smith", "ez", "bar", "seated", "standing",
         "lying", "incline", "decline", "wide", "close", "grip", "alternate", "single", "one", "arm", "leg", "with", "on", "the",
         "a", "ball", "bodyweight", "weighted", "reverse", "underhand", "overhead"}


def from_transcript(text, names, hold=20, gap=25):
    """[(start, end, label)] for each exercise named in the transcript: its first mention, until `hold` seconds later or the
    next exercise (whichever is first). The same exercise mentioned again within `gap` seconds is the same part. `names`
    is a list of exercise names (the library). Only whole names with two or more words, or one long distinctive word
    (8+ letters, like 'deadlift' or 'burpee'), count, so 'squat' in a sentence does not."""
    def key(n):
        return " ".join(_stem(w) for w in _norm_name(n).split())
    wanted = {}
    for n in names:
        # the name as listed, and again without gear / position words ("Barbell Hip Thrust" is also said as "hip thrust")
        for k in {key(n), " ".join(w for w in key(n).split() if w not in _GEAR)}:
            if k and (len(k.split()) >= 2 or len(k) >= 8):
                wanted.setdefault(k, k.title())   # named as it was said, not as the library lists it
    hits = []
    for sec, spoken in transcript_lines(text):
        said = " " + key(spoken) + " "
        # longest names first, so "bulgarian split squat" is found before "split squat"
        found = [(k, n) for k, n in sorted(wanted.items(), key=lambda kv: -len(kv[0])) if " " + k + " " in said]
        taken = said
        for k, n in found:
            if " " + k + " " in taken:
                taken = taken.replace(" " + k + " ", " ")
                hits.append((sec, n))
    out, last_seen = [], {}
    for sec, n in sorted(hits):
        if n in last_seen and sec - last_seen[n] < gap:
            last_seen[n] = sec
            continue
        last_seen[n] = sec
        out.append((sec, n))
    parts = []
    for i, (sec, n) in enumerate(out):
        end = min(sec + hold, out[i + 1][0]) if i + 1 < len(out) else sec + hold
        if end - sec >= 3:
            parts.append((sec, end, n[:50]))
    return parts[:20]

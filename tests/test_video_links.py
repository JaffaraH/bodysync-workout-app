"""Pasted-link classification: what each site's link can do, and hostile links are refused."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from video_links import classify  # noqa: E402

# YouTube in all its shapes -> one canonical link, time-markable and slowable
for url in ["https://www.youtube.com/watch?v=dQw4w9WgXcQ", "youtu.be/dQw4w9WgXcQ?si=abc",
            "https://m.youtube.com/shorts/dQw4w9WgXcQ", "https://www.youtube.com/embed/dQw4w9WgXcQ"]:
    k = classify(url)
    assert k.kind == "youtube" and k.video_id == "dQw4w9WgXcQ" and k.can_time_mark and k.can_slow, url
assert classify("https://youtu.be/dQw4w9WgXcQ?t=1m30s").start == 90
assert classify("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=45").start == 45
assert classify("https://www.youtube.com/watch?v=short").kind == "rejected"
assert classify("https://www.youtube.com/playlist?list=PL123").kind == "page"

# Other social sites: show only, never cut or slowed
for url, kind in [("https://www.pinterest.com/pin/123456/", "pinterest"), ("https://pin.it/abc", "pinterest"),
                  ("https://www.instagram.com/reel/Cxyz/", "instagram"), ("https://www.facebook.com/watch/?v=1", "facebook"),
                  ("https://fb.watch/abc/", "facebook"), ("https://www.tiktok.com/@a/video/123", "tiktok"),
                  ("https://vm.tiktok.com/abc/", "tiktok")]:
    k = classify(url)
    assert k.kind == kind and not k.can_time_mark and not k.can_slow, url
assert classify("https://pin.it/abc").needs_resolve and classify("https://fb.watch/abc/").needs_resolve
assert not classify("https://www.instagram.com/someuser/").can_embed  # a profile is not a post

# Exercise-library sites and direct pictures
assert classify("https://www.gr8flex.com/workout").kind == "page"
g = classify("https://images.squarespace-cdn.com/content/x/1_1.gif?format=750w")
assert g.kind == "image" and g.can_embed

# Hostile or broken input never gets through, and never raises
for bad in ["", "   ", "javascript:alert(1)", "file:///etc/passwd", "data:text/html,hi", "ftp://x.com/a",
            "http://localhost:8501", "http://127.0.0.1/x", "http://192.168.1.1/", "http://169.254.169.254/latest",
            "http://[::1]/", "http://intranet/x", "https://user:pw@evil.com/", "https://a.com/ b", "x" * 3000]:
    assert classify(bad).kind == "rejected", bad
assert classify(None).kind == "rejected"

# Pinterest / Instagram / Facebook / TikTok videos: a plain "no" that names the way that works; YouTube and pages are not refused
import video_links as vl  # noqa: E402
for k in ("pinterest", "instagram", "facebook", "tiktok"):
    m = vl.unsupported_message(k)
    assert "screen-record" in m and k.capitalize() in m.replace("Tiktok", "TikTok").replace("TikTok", "Tiktok"), (k, m)
for k in ("youtube", "page", "image", "rejected", "", None):
    assert vl.unsupported_message(k) == "", k

# the loop page: a chosen YouTube part loops from its own start; anything else gets no page; nothing odd can reach the page
import link_meta as _lm  # noqa: E402
_h = _lm.loop_html({"kind": "youtube", "url": "https://www.youtube.com/watch?v=I86k4ZuGJc0", "start": 273, "end": 275})
assert "var S=273,E=275" in _h and "'I86k4ZuGJc0'" in _h and "seekTo(S" in _h and "mute" in _h
assert _lm.loop_html({"kind": "youtube", "url": "https://youtu.be/I86k4ZuGJc0", "start": 5, "end": 5}) == ""      # no part chosen
assert _lm.loop_html({"kind": "youtube", "url": "https://youtu.be/I86k4ZuGJc0", "start": 9, "end": 3}) == ""      # backwards
assert _lm.loop_html({"kind": "pinterest", "url": "https://pin.it/x", "start": 1, "end": 9}) == ""
assert _lm.loop_html({"kind": "youtube", "url": "javascript:alert(1)", "start": 1, "end": 9}) == ""
assert "alert" not in _lm.loop_html({"kind": "youtube", "url": "https://www.youtube.com/watch?v=I86k4ZuGJc0", "start": "1);alert(1);(", "end": "9"})   # text is never put on the page, only whole numbers
assert _lm.loop_html(None) == "" and _lm.loop_html({}) == ""
_h2 = _lm.loop_html({"kind": "youtube", "url": "https://www.youtube.com/watch?v=I86k4ZuGJc0", "start": "7", "end": 1e9})
assert "alert" not in _h2
print("all passed")

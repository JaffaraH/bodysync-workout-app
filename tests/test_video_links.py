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
print("all passed")

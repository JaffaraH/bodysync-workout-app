"""Try to break the import code: hostile, random and absurd input must never raise, and must never be let through.

Every function that takes text from a person or from the internet is fed the same pile of nasty strings. A new importer
should be added to FUNCS here the day it is written (see docs/NEW_FEATURE_PLAYBOOK.md).
"""
import random
import string
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import link_meta as lm  # noqa: E402
import page_import as pi  # noqa: E402
import tagger as tg  # noqa: E402
import video_links as vl  # noqa: E402

NASTY = ["", " ", "\x00", "\n\n", "a" * 100_000, "http://", "https://", "https:///x", "http://[::1", "http://0x7f.1/", "http://2130706433/",
         "http://localhost:8501/\x00", "https://a.com/%00%0d%0a", "javascript:alert(1)", "data:text/html;base64,AAAA", "file:///etc/passwd",
         "ftp://x", "//evil.com", "https://user:pw@a.com", "https://a.com:99999999/", "https://xn--e1afmkfd.xn--p1ai/", "‮", "🏋️" * 500,
         "<script>alert(1)</script>", "'; DROP TABLE routines; --", "{{7*7}}", "${jndi:ldap://x}", "0:00\n" * 5000, "99:99:99 x", "-1:00 neg",
         "1:2:3:4:5 many", "1e999", None, 0, [], {}]
RAND = ["".join(random.Random(i).choices(string.printable, k=random.Random(i).randint(1, 300))) for i in range(200)]

# link classification: nothing hostile gets through as a usable address
for s in NASTY + RAND:
    k = vl.classify(s)
    assert k.kind in ("youtube", "pinterest", "instagram", "facebook", "tiktok", "image", "page", "rejected"), (s, k)
    if k.kind != "rejected":
        assert k.url.startswith(("http://", "https://")) and "@" not in k.url.split("/")[2], (s, k)
for private in ("http://127.0.0.1", "http://10.0.0.5/x", "http://169.254.169.254", "http://192.168.0.1", "http://[::ffff:127.0.0.1]/", "http://0.0.0.0/",
                "http://localhost", "http://metadata.google.internal/", "http://printer.local/"):
    assert vl.classify(private).kind == "rejected", private

# cleaning, timestamps, tags, page reading: never raise
for s in NASTY + RAND:
    lm.canonical(s)
    lm.timestamps(s if isinstance(s, str) or s is None else str(s))
    lm.seconds(s if isinstance(s, str) or s is None else str(s))
    lm.windows(lm.timestamps(s if isinstance(s, str) else ""), 100)
    tg.tag(s if isinstance(s, str) or s is None else str(s), s if isinstance(s, str) or s is None else "")
    if isinstance(s, str):
        pi.parse_moves(s, "https://a.com/x")
        lm._og(s)
        lm._clean_title(s)
        lm.embed_url("youtube", s), lm.embed_url("instagram", s), lm.embed_url("pinterest", s)
# damaged saved data must never crash a workout
for bad in ({}, {"kind": "youtube", "url": "x"}, {"kind": "youtube", "url": "https://www.youtube.com/watch?v=ay15dc2cvm0", "start": "bad", "end": None},
            {"kind": "youtube", "url": "https://www.youtube.com/watch?v=ay15dc2cvm0", "start": -5, "end": 1e400}):
    lm.player_src(bad)
assert lm.player_src({"kind": "nope", "url": "x"}) == ""

# a hostile page: a million tags, deep nesting, huge attributes
evil = "<div>" * 20000 + "<img src='" + "a" * 50000 + ".gif'><h3>" + "x" * 50000 + "</h3>" + "<img src=javascript:alert(1)>" * 1000
assert all(m["url"].startswith("http") for m in pi.parse_moves(evil, "https://a.com/"))
assert all(len(m["name"]) <= 50 for m in pi.parse_moves(evil, "https://a.com/"))

# whatever a page says, an exercise record made from it has the same, safe shape
import exercise_data as ed  # noqa: E402
x = ed.make_custom("<script>alert(1)</script>", "chest", "body only", False, "", [], tags=["<b>x</b>"] * 30, source="javascript:alert(1)" * 50,
                   link={"kind": "youtube", "url": "https://www.youtube.com/watch?v=ay15dc2cvm0", "start": 5, "end": 9})
assert len(x["tags"]) == 1 and len(x["source"]) <= 200 and x["link"]["start"] == 5
print("all passed")

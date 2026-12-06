"""'Watch and tap' for a YouTube video: the person plays it (fast, skipping the talking) and taps where each workout move
starts and ends. Returns those marks; nothing from the video is downloaded (it is YouTube's own embedded player).

The page itself is components/yt_marker/index.html (hand-written Streamlit component, no build step).
clean_marks() is the part that must be trusted: whatever the browser sends back is checked here before it is used.
"""
from pathlib import Path

import streamlit.components.v1 as components

MAX_MARKS = 20
_component = None   # created on first use, so importing this module (and testing it) needs no running app


def clean_marks(value, total=0):
    """The component's answer as a safe list of {'start', 'end'} whole seconds: numbers only, start < end, in time order,
    at most MAX_MARKS, and inside the video when its length (total, seconds) is known. Anything else is dropped."""
    out = []
    for m in value if isinstance(value, list) else []:
        try:
            a, b = int(m["start"]), int(m["end"])
        except (TypeError, ValueError, KeyError, OverflowError):
            continue
        if 0 <= a < b and (not total or b <= total):
            out.append({"start": a, "end": b})
    return sorted(out, key=lambda x: x["start"])[:MAX_MARKS]


def marker(video_id="", key="", marks=(), src=""):
    """Draw the player with tap buttons for a YouTube video_id, OR for a video file served by this app (src, like
    '/app/static/uploads/x.mp4'); returns the cleaned marks so far ([] until the person taps)."""
    global _component
    if _component is None:
        _component = components.declare_component("yt_marker", path=str(Path(__file__).parent / "components" / "yt_marker"))
    return clean_marks(_component(video_id=video_id, src=src if str(src).startswith('/app/static/uploads/') else '', marks=list(marks), key=key, default=[]))

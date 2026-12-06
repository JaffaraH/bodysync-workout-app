"""Cutting a video into moves: pure cut logic always; the ffmpeg parts only when ffmpeg is installed."""
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import segmenter as sg  # noqa: E402

# --- pure logic ---
assert sg.segments([4, 8], 12) == [(0.0, 4), (4, 8), (8, 12.0)]
assert sg.segments([], 5) == [(0.0, 5.0)] and sg.segments([0, 5, 99, -1], 5) == [(0.0, 5.0)]
assert sg.join([4, 8], 0) == [8] and sg.join([4, 8], 5) == [4, 8]
assert sg.split([], 10, 0) == [5.0]
assert sg.split([], 1.5, 0) == [] and sg.split([5], 10, 0) == [2.5, 5]      # halves must stay >= 1 s
assert len(sg.segments(sg.split(list(range(1, 20)), 40, 0), 40)) <= sg.MAX_MOVES
assert sg.stamp(83.4) == "1:23" and sg.stamp(5) == "0:05"
assert sg.sniff(b"\x00\x00\x00\x18ftypmp42") == "mp4" and sg.sniff(b"\x1a\x45\xdf\xa3....") == "webm"
assert sg.sniff(b"<html>hello") == "" and sg.sniff(b"MZ\x90\x00") == "" and sg.sniff(b"") == ""
assert sg.save_temp(b"not a video at all") == ""
assert sg.detect(np.zeros((10, sg.H, sg.W, 3), np.uint8)) == []                   # too short to cut
assert sg.detect(np.full((200, sg.H, sg.W, 3), 90, np.uint8)) == []              # a still picture: nothing to find

if not sg.available():
    print("ffmpeg not installed: skipped the video checks\nall passed"); raise SystemExit

# --- synthetic workout videos (drawn stick figures with captions; the same maker as the trial) ---
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "experiments" / "segment_trial"))
import gen  # noqa: E402

tmp = Path(tempfile.mkdtemp(prefix="bs_test_"))


def make(name, seg, n, case="B", seed=2):
    gen.SEG, gen.N = seg, n
    gen.make(case, seed, str(tmp / name))
    return str(tmp / name)


a = Path(make("a.mp4", 4.0, 5))                                                   # five 4 s moves, cuts at 4 8 12 16
assert abs(sg.duration(str(a)) - 20) < 0.5 and sg.duration(str(tmp / "missing.mp4")) == 0.0
cuts = sg.detect(sg.load_frames(str(a)))
assert len(cuts) == 4 and all(abs(c - 4 * (i + 1)) < 0.7 for i, c in enumerate(cuts)), cuts

assert sg.detect(sg.load_frames(make("one.mp4", 10.0, 1))) == []                  # one long move: no cuts
assert sg.detect(sg.load_frames(make("one2.mp4", 5.0, 1, "C"))) == []             # ... also with no caption

short = sg.detect(sg.load_frames(make("short.mp4", 1.5, 8)))                      # 1.5 s moves in a 12 s clip
assert len(short) >= 6 and all(abs(c / 1.5 - round(c / 1.5)) < 0.35 for c in short), short

gif = sg.clip_gif(str(a), 4, 8)
assert gif[:6] in (b"GIF89a", b"GIF87a") and len(gif) < 900_000
assert sg.clip_gif(str(tmp / "missing.mp4"), 0, 3) == b""

d = sg.save_temp(a.read_bytes()); assert d.endswith(".mp4") and Path(d).exists(); sg.discard(d); sg.discard(d)
assert not Path(d).exists()
print("all passed")

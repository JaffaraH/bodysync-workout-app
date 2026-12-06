"""Cut a workout video into single moves. No AI, no network: numpy + ffmpeg on a file the person gave us.

How it finds the cuts (trial and numbers: experiments/segment_trial/README.md):
  1. Read the video at 12 pictures a second, shrunk to 64x112 (ffmpeg).
  2. Compare every moment with every other moment (a "self-similarity matrix"). Repeating motion (reps) looks like
     itself, so it is ignored; a new move or a changed caption looks different and shows up as a sustained change.
     (Foote 2000, a classic segmentation method.)
  3. Score three regions separately so a changed caption is not drowned out by a body that keeps moving:
     the body area, the top strip and the bottom strip (where captions usually sit).
  4. Keep the strongest peaks that are at least MIN_GAP seconds apart.

Everything that touches ffmpeg runs with a timeout and a file-only protocol whitelist (a video container must not be
able to make ffmpeg open network addresses). The pure parts (cuts, join, split) are tested without ffmpeg.
"""
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np

FPS = 12               # analysis pictures per second
W, H = 64, 112         # analysis size
BAND = 20              # rows of the top and bottom caption strips
MIN_GAP = 1.0          # seconds: shortest move we will suggest
MIN_Z = 2.0            # how far above the video's own "normal" a change must be (robust z-score)
STRIP_WEIGHT = 0.35     # strips also see legs and heads, so their score counts for less than the body's
MIN_STRENGTH = 0.08    # and a floor on the raw change, so a video with no real change never gets a cut
SHORT_CLIP = 16       # seconds: up to this long a video is assumed to hold quick moves
MAX_SECONDS = 180      # longer videos are cut off here (analysis time and storage)
MAX_MOVES = 20
CLIP_SECONDS = 6       # a move's looping preview is at most this long
_TIMEOUT = 90
_SAFE = ["-protocol_whitelist", "file,pipe"]   # before -i: never open network addresses named inside a file


def available():
    """True when ffmpeg and ffprobe are installed (the hosted app gets them from packages.txt)."""
    return bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def sniff(data):
    """File type from its first bytes, so a renamed file is not trusted: 'mp4' (also mov/m4v), 'webm' or ''."""
    if data[4:8] == b"ftyp":
        return "mp4"
    if data[:4] == b"\x1a\x45\xdf\xa3":
        return "webm"
    return ""


# --- pure logic (tested) -------------------------------------------------------------------------------
def foote(feat, L=8):
    """Novelty per moment: high where the last ~0.7 s looks like itself, the next ~0.7 s looks like itself and the
    two look unlike each other. Returns (robust z-score, strength). Strength is the raw change, 0..1."""
    f = feat - feat.mean(0)
    f = f / (np.linalg.norm(f, axis=1, keepdims=True) + 1e-9)
    S = f @ f.T
    x = np.arange(-L, L) + 0.5
    g = np.exp(-0.5 * x ** 2 / (L / 2) ** 2)
    K = np.outer(g, g) * np.sign(np.outer(x, x))
    n = len(f)
    nov = np.zeros(n)
    for i in range(L, n - L):
        nov[i] = (S[i - L:i + L, i - L:i + L] * K).sum()
    nov /= np.abs(K).sum()
    mid = nov[L:n - L] if n > 2 * L else nov
    med = np.median(mid)
    mad = np.median(np.abs(mid - med)) * 1.4826 + 1e-3   # the floor stops a perfectly still video from exploding
    return (nov - med) / mad, nov


def _blocks(a):
    """4x4 block means of every picture -> one feature row per moment."""
    n, h, w, _ = a.shape
    h, w = h // 4 * 4, w // 4 * 4
    return a[:, :h, :w].reshape(n, h // 4, 4, w // 4, 4, 3).mean((2, 4)).reshape(n, -1)


def detect(frames, fps=FPS, min_gap=MIN_GAP, max_cuts=MAX_MOVES - 1):
    """Cut times in seconds, in order. frames: uint8 array (n, H, W, 3). Never more than max_cuts."""
    a = frames.astype(np.float32)
    n = len(a)
    if n < 4 * 8:  # under ~2.7 s there is nothing to cut
        return []
    regions = [a[:, BAND:H - BAND], a[:, :BAND], a[:, H - BAND:]]   # body, top strip, bottom strip
    z = np.full(n, -9.0)
    raw = np.zeros(n)
    # Short clips hold short moves, so they get a short look-around window (0.7 s); longer videos get 1 s, which ignores
    # the repeating motion inside a move better. Measured: experiments/segment_trial/README.md.
    L = 8 if n / fps <= SHORT_CLIP else 12
    for k, r in enumerate(regions):
        zr, nr = foote(_blocks(r), L)
        w = 1.0 if k == 0 else STRIP_WEIGHT
        z = np.maximum(z, zr * w)
        raw = np.maximum(raw, nr * w)
    gap = max(min_gap, 2 * L / fps)   # one change makes a wide bump; keep only its top
    ok = (z >= MIN_Z) & (raw >= MIN_STRENGTH)
    picked = []
    for i in sorted(np.flatnonzero(ok), key=lambda k: -z[k]):   # strongest first
        if len(picked) >= max_cuts:
            break
        if all(abs(i - j) / fps >= gap for j in picked):
            picked.append(i)
    return sorted(round(i / fps, 2) for i in picked)


def segments(cuts, duration):
    """[(start, end), ...] from cut times and the video length. Cuts outside (0, duration) are ignored."""
    edges = [0.0] + sorted({c for c in cuts if 0 < c < duration}) + [float(duration)]
    return [(a, b) for a, b in zip(edges, edges[1:]) if b - a > 0.05]


def join(cuts, i):
    """Remove the cut after segment i (it and the next one become one move)."""
    cuts = sorted(cuts)
    return cuts[:i] + cuts[i + 1:] if 0 <= i < len(cuts) else cuts


def split(cuts, duration, i, min_len=1.0):
    """Add a cut in the middle of segment i. Unchanged when either half would be shorter than min_len."""
    segs = segments(cuts, duration)
    if not 0 <= i < len(segs):
        return sorted(cuts)
    a, b = segs[i]
    if b - a < 2 * min_len or len(segs) >= MAX_MOVES:
        return sorted(cuts)
    return sorted(set(cuts) | {round((a + b) / 2, 2)})


def stamp(seconds):
    """83.4 -> '1:23'"""
    s = int(seconds)
    return f"{s // 60}:{s % 60:02d}"


# --- ffmpeg (needs the real program; tested when it is installed) ---------------------------------------
def _run(args, **kw):
    return subprocess.run(args, capture_output=True, timeout=_TIMEOUT, **kw)


def save_temp(data):
    """Write the upload to a private temp file with the right extension. Returns its path, or '' if it isn't a video."""
    kind = sniff(data[:16])
    if not kind:
        return ""
    fd = tempfile.NamedTemporaryFile(prefix="bodysync_", suffix=f".{kind}", delete=False)
    with fd:
        fd.write(data)
    return fd.name


def discard(path):
    """Delete the temp video. Safe to call twice."""
    if path:
        Path(path).unlink(missing_ok=True)


def duration(path):
    """Length in seconds, or 0.0 when ffprobe can't read the file."""
    try:
        r = _run(["ffprobe", *_SAFE, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path], text=True)
        return max(0.0, float(r.stdout.strip()))
    except (ValueError, subprocess.TimeoutExpired, OSError):
        return 0.0


def load_frames(path, start=0):
    """The video as small pictures, uint8 (n, H, W, 3), MAX_SECONDS of it starting at `start` seconds. Empty when it can't
    be read."""
    try:
        r = _run(["ffmpeg", "-loglevel", "error", *_SAFE, *(["-ss", f"{max(0.0, start):.2f}"] if start else []),
                  "-t", str(MAX_SECONDS), "-i", path, "-an",
                  "-vf", f"fps={FPS},scale={W}:{H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"])
    except (subprocess.TimeoutExpired, OSError):
        return np.zeros((0, H, W, 3), np.uint8)
    n = len(r.stdout) // (W * H * 3)
    return np.frombuffer(r.stdout[:n * W * H * 3], np.uint8).reshape(n, H, W, 3)


def clip_gif(path, start, end, maxlen=None):
    """One move as a small looping GIF (bytes), at most `maxlen` (default CLIP_SECONDS) long. b'' when it can't be made."""
    length = max(0.5, min(end - start, maxlen or CLIP_SECONDS))
    vf = "fps=10,scale=240:-2:flags=lanczos,split[a][b];[a]palettegen=max_colors=64[p];[b][p]paletteuse"
    try:
        r = _run(["ffmpeg", "-loglevel", "error", *_SAFE, "-ss", f"{start:.2f}", "-t", f"{length:.2f}", "-i", path, "-an",
                  "-vf", vf, "-loop", "0", "-f", "gif", "-"])
    except (subprocess.TimeoutExpired, OSError):
        return b""
    return r.stdout if r.returncode == 0 else b""

"""Suggest which parts of a video are real workout (reps) and which are talking. No AI, numpy only.

Idea (trial and numbers: experiments/workout_detect_trial/README.md): reps repeat on a steady beat, talking does not.
  1. motion per moment  = how much the picture changed since the last moment (frames from segmenter.load_frames).
  2. steady beat        = does the last/next ~6 s of motion repeat itself every 0.8-4 s? (autocorrelation, as in RepNet's
                          "does the video repeat itself" idea, but simple).
  3. workout            = a beat AND enough motion AND it lasts at least 2 s.
It only SUGGESTS: the page pre-ticks suggested parts, shows the rest, and one tap flips any of them. A held pose (plank)
or a single shown rep has no beat and can never be found this way.
"""
import numpy as np

FPS = 12              # must match segmenter.FPS
BEAT_MIN = 0.35       # autocorrelation peak that counts as "a steady beat" (0..1)
MOTION_MIN = 0.08     # smoothed motion needed (in the units of motion(): 0..1 of full-range change)
SPAN = 3              # moments (0.25 s) between the two pictures that are compared
MIN_SECONDS = 2.0     # shorter runs are noise


def motion(frames):
    """Per-moment motion 0..1: mean absolute change of the grey picture since the previous moment. Slow camera drift and
    lighting changes are mostly removed by taking away each picture's own average brightness first."""
    if len(frames) <= SPAN:       # too short to compare anything: no motion
        return np.zeros(len(frames))
    g = frames.astype(np.float32).mean(3)
    g = g - g.mean((1, 2), keepdims=True)
    d = np.abs(g[SPAN:] - g[:-SPAN]).mean((1, 2)) / 255.0      # compare with 0.25 s ago, not the last picture: copes with
    return np.concatenate([np.zeros(SPAN), d]) * 4.0         # duplicated GIF frames and any frame rate; x4 = readable scale


def _smooth(x, w):
    return np.convolve(x, np.ones(w) / w, "same")


def beat(e, win=6 * FPS, lo=int(0.8 * FPS), hi=4 * FPS):
    """Per moment: strength (0..1) of the strongest repeat of the surrounding `win` moments at a lag of 0.8-4 s."""
    out = np.zeros(len(e))
    step = FPS // 2
    for i in range(0, len(e), step):
        w = e[max(0, i - win // 2): i + win // 2]
        if len(w) <= hi + FPS:
            continue
        w = w - w.mean()
        d = float(w @ w) + 1e-9
        out[i:i + step] = max(float(w[:-k] @ w[k:]) for k in range(lo, hi)) / d
    return out


def runs(mask, min_len):
    """[(start, end)] of consecutive True moments at least min_len long."""
    out, i = [], 0
    while i < len(mask):
        if mask[i]:
            j = i
            while j < len(mask) and mask[j]:
                j += 1
            if j - i >= min_len:
                out.append((i, j))
            i = j
        else:
            i += 1
    return out


def workout_mask(frames):
    """True for every moment that looks like reps (see the module note)."""
    e = motion(frames)
    if len(e) < 2 * FPS:          # under 2 s there is nothing to judge
        return np.zeros(len(e), bool)
    m = (beat(e) > BEAT_MIN) & (_smooth(e, FPS) > MOTION_MIN)
    out = np.zeros(len(m), bool)
    for a, b in runs(_smooth(m.astype(float), FPS) > 0.5, int(MIN_SECONDS * FPS)):
        out[a:b] = True
    return out


def suggest(frames, segs):
    """One True/False per (start, end) segment in seconds: True when at least half of it looks like reps."""
    mask = workout_mask(frames)
    out = []
    for a, b in segs:
        part = mask[int(a * FPS): max(int(a * FPS) + 1, int(b * FPS))]
        out.append(bool(len(part) and part.mean() >= 0.5))
    return out

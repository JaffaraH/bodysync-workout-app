"""Pixel trial: REAL exercise GIFs (the owner's own saved clips, read locally, nothing copied or sent) as the workout parts,
SYNTHETIC talking-head clips as the talking parts (no real talking footage was available). Run from the repo root:
  .venv/bin/python experiments/workout_detect_trial/pixel_trial.py [folder with gifs]"""
import glob
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageSequence

sys.path.insert(0, str(Path(__file__).resolve().parent))
import workout_hint as wh  # noqa: E402

W, H, FPS = 64, 112, 12


def gif_frames(path):
    """A GIF as uint8 (n, H, W, 3) at 12 fps (by time), or None when it can't be read."""
    try:
        im = Image.open(path); t, out, nxt = 0.0, [], 0.0
        for fr in ImageSequence.Iterator(im):
            dur = fr.info.get("duration", 100) / 1000
            while nxt < t + dur:
                out.append(np.asarray(fr.convert("RGB").resize((W, H))))
                nxt += 1 / FPS
            t += dur
        return np.array(out) if len(out) >= FPS * 2 else None
    except Exception:
        return None


def talk_clip(secs, rng, shake=0.0, gestures=1.0):
    """Synthetic talking head: fixed room, a head with a flickering mouth, nodding, sometimes a hand gesture, optional shake."""
    n = int(secs * FPS)
    bg = rng.integers(60, 180, (H, W, 3)).astype(np.float32)
    bg = np.asarray(Image.fromarray(bg.astype(np.uint8)).resize((8, 14)).resize((W, H), Image.BILINEAR)).astype(np.float32)
    out = np.empty((n, H, W, 3), np.uint8)
    yy, xx = np.mgrid[:H, :W]; ox = oy = 0.0
    gest = set(rng.integers(0, n, int(gestures * secs / 6)))
    gl = {}
    for g in gest:
        for k in range(8): gl[g + k] = k
    for i in range(n):
        f = bg.copy()
        cy = 40 + 2 * np.sin(i / 7) + rng.normal(0, .3); cx = 32 + 1.5 * np.sin(i / 11)
        f[((yy - cy) / 18) ** 2 + ((xx - cx) / 12) ** 2 < 1] = (210, 170, 150)
        f[(abs(yy - (cy + 8)) < 2 + rng.integers(0, 3)) & (abs(xx - cx) < 5)] = (120, 40, 40)
        if i in gl:
            f[60 + gl[i] * 2: 72 + gl[i] * 2, 10 + gl[i] * 5: 22 + gl[i] * 5] = (230, 200, 180)
        if shake:
            ox += rng.normal(0, shake); oy += rng.normal(0, shake); ox *= .9; oy *= .9
            f = np.roll(f, (int(round(oy)), int(round(ox))), (0, 1))
        out[i] = np.clip(f + rng.normal(0, 2, f.shape), 0, 255)
    return out


def make(rng, clips, hard):
    parts, truth = [], []
    for _ in range(int(rng.integers(3, 6))):
        t = talk_clip(rng.uniform(20, 45), rng, shake=1.2 if hard else 0.0, gestures=3 if hard else 1)
        parts.append(t); truth.append(np.zeros(len(t), bool))
        c = clips[rng.integers(len(clips))]
        reps = np.concatenate([c] * int(np.ceil(10 * FPS / len(c))))[: int(rng.uniform(8, 16) * FPS)]
        parts.append(reps); truth.append(np.ones(len(reps), bool))
    return np.concatenate(parts), np.concatenate(truth)


def score(pred, truth):
    tp = (pred & truth).sum(); fp = (pred & ~truth).sum(); fn = (~pred & truth).sum()
    segs = wh.runs(truth, 1)
    found = np.mean([pred[a:b].mean() >= .5 for a, b in segs])
    return tp / max(1, tp + fp), tp / max(1, tp + fn), found


if __name__ == "__main__":
    folder = sys.argv[1] if len(sys.argv) > 1 else str(Path.home() / "Downloads")
    clips = [c for c in (gif_frames(p) for p in sorted(glob.glob(folder + "/*.gif"))[:60]) if c is not None]
    print(f"{len(clips)} real exercise clips")
    for hard in (False, True):
        res = {"A motion only": [], "D beat + motion + length": []}
        for seed in range(12):
            rng = np.random.default_rng(seed); v, y = make(rng, clips, hard)
            e = wh.motion(v)
            res["A motion only"].append(score(wh._smooth(e, FPS) > 0.12, y))
            res["D beat + motion + length"].append(score(wh.workout_mask(v), y))
        print("HARD (shake + gestures)" if hard else "EASY")
        for k, r in res.items():
            a = np.mean(r, 0); print(f"  {k:26s} precision {a[0]:.2f}  recall {a[1]:.2f}  moves found {a[2]:.2f}")

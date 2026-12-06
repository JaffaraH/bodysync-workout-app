"""Trial: tell WORKOUT parts from TALKING parts of a video using only how much the picture moves (no AI).
Signal-level simulation (NOT pixels): each video is a motion-energy-per-frame series built from labelled parts.
Methods compared on the same made-up videos; numbers go in README.md. Run: .venv/bin/python experiments/workout_detect_trial/trial.py"""
import numpy as np

FPS = 12


def part(kind, secs, rng):
    n = int(secs * FPS)
    t = np.arange(n) / FPS
    noise = np.abs(rng.normal(0, 1, n)) * 0.01
    if kind == "talk":      # head and mouth: small, jittery, no beat; now and then a hand gesture
        e = 0.03 + 0.02 * np.abs(np.convolve(rng.normal(0, 1, n), np.ones(5) / 5, "same"))
        for _ in range(rng.integers(0, 3)):
            i = rng.integers(0, n); e[i:i + FPS // 2] += rng.uniform(0.05, 0.2)
        return e + noise
    if kind == "move":      # reps: whole-body motion with a steady beat (0.3-1 Hz), 3-10 reps
        f = rng.uniform(0.3, 1.0); amp = rng.uniform(0.12, 0.5)
        return 0.04 + amp * np.abs(np.sin(np.pi * f * t + rng.uniform(0, 3))) * rng.uniform(0.8, 1.1) + noise * 3
    if kind == "hold":      # plank/wall-sit: almost no motion (looks like talking by motion alone)
        return 0.03 + 0.01 * rng.random(n) + noise
    if kind == "broll":     # cutaway, animation, title card: big changes, no beat
        e = np.zeros(n); i = 0
        while i < n:
            L = rng.integers(FPS, 3 * FPS); e[i:i + L] = rng.uniform(0.05, 0.4); i += L
        return e + noise * 3
    if kind == "demo1":     # instructor shows ONE rep while explaining: a single burst
        e = 0.03 + noise; i = rng.integers(0, max(1, n - 2 * FPS)); e[i:i + 2 * FPS] += 0.3
        return e


def make(rng, workout_ratio):
    """A talking-heavy video: a list of (kind, secs) -> energy series + per-frame truth (1 = workout)."""
    kinds, e, y = [], [], []
    for _ in range(rng.integers(5, 9)):
        k = rng.choice(["talk", "talk", "move", "broll", "demo1", "hold"], p=[.25, .25, .3 * workout_ratio / .3 if False else .3, .08, .07, .05])
        secs = rng.uniform(25, 70) if k == "talk" else rng.uniform(4, 16)
        s = part(k, secs, rng); e.append(s); y.append(np.full(len(s), 1 if k == "move" else 0)); kinds.append(k)
    return np.concatenate(e), np.concatenate(y), kinds


def smooth(x, w):
    return np.convolve(x, np.ones(w) / w, "same")


def periodicity(e, win=6 * FPS, lo=int(.8 * FPS), hi=int(4 * FPS)):
    """Per frame: how strongly the last/next `win` frames repeat themselves (autocorrelation peak, 0..1)."""
    out = np.zeros(len(e))
    for i in range(0, len(e), FPS // 2):
        w = e[max(0, i - win // 2): i + win // 2]
        if len(w) < win // 2:
            continue
        w = w - w.mean(); d = (w @ w) + 1e-9
        ac = np.array([w[:-k] @ w[k:] for k in range(lo, min(hi, len(w) - FPS))]) / d if len(w) > hi else np.zeros(1)
        out[i:i + FPS // 2] = ac.max() if len(ac) else 0
    return out


def runs(mask, min_len):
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


METHODS = {
    "A energy only":      lambda e: smooth(e, FPS) > 0.12,
    "B beat only":        lambda e: periodicity(e) > 0.35,
    "C beat + energy":    lambda e: (periodicity(e) > 0.35) & (smooth(e, FPS) > 0.08),
    "D beat+energy+len":  lambda e: _len(((periodicity(e) > 0.35) & (smooth(e, FPS) > 0.08))),
}


def _len(m):
    out = np.zeros(len(m), bool)
    for a, b in runs(smooth(m.astype(float), FPS) > 0.5, 2 * FPS):
        out[a:b] = True
    return out


def score(pred, truth):
    tp = (pred & (truth == 1)).sum(); fp = (pred & (truth == 0)).sum(); fn = (~pred & (truth == 1)).sum()
    p = tp / max(1, tp + fp); r = tp / max(1, tp + fn)
    segs = runs(truth == 1, 1)
    found = np.mean([pred[a:b].mean() >= 0.5 for a, b in segs]) if segs else np.nan
    false_runs = sum(1 for a, b in runs(pred, 2 * FPS) if truth[a:b].mean() < 0.3)
    return p, r, found, false_runs / (len(truth) / FPS / 60)


if __name__ == "__main__":
    res = {m: [] for m in METHODS}
    for seed in range(200):
        rng = np.random.default_rng(seed)
        e, y, _ = make(rng, 1.0)
        for m, f in METHODS.items():
            res[m].append(score(f(e), y))
    print(f"{'method':20s} precision recall  moves-found false-parts/min")
    for m, v in res.items():
        a = np.nanmean(np.array(v), 0)
        print(f"{m:20s} {a[0]:9.2f} {a[1]:6.2f} {a[2]:11.2f} {a[3]:14.2f}")

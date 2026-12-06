"""Trial segmentation methods on the synthetic videos. No AI, only numpy + ffmpeg.
Tune each method's one parameter on seeds 0,1; report on held-out seed 2 (so a lucky setting can't flatter it)."""
import json, re, subprocess, sys
import numpy as np

FA, TOL, CASES = 8, 0.6, "ABCDEF"          # analysis fps, match tolerance (s)
BAND = 20                                   # top rows of the 112-row analysis frame = caption area


def load(path):
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", path, "-vf", f"fps={FA},scale=64:112", "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, 112, 64, 3).astype(np.float32)


def ffmpeg_scores(path):
    """ffmpeg's own scene score per frame (what simple 'scene change' tools use)."""
    r = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", path, "-vf", "select='gte(scene,0)',metadata=print:key=lavfi.scene_score:file=-",
                        "-an", "-f", "null", "-"], capture_output=True, text=True).stdout
    ts = [float(x) for x in re.findall(r"pts_time:([\d.]+)", r)]
    sc = [float(x) for x in re.findall(r"scene_score=([\d.]+)", r)]
    return np.array(ts), np.array(sc)


def peaks(score, thr, min_dist_s, fs=FA):
    """Greedy peak picking: strongest first, nothing closer than min_dist_s to one already taken."""
    idx = [i for i in np.argsort(-score) if score[i] >= thr]
    taken = []
    for i in idx:
        if all(abs(i - j) / fs >= min_dist_s for j in taken):
            taken.append(i)
    return sorted(t / fs for t in taken)


def foote(feat, L=8):
    """Self-similarity matrix + checkerboard kernel novelty (Foote 2000, classic non-AI segmentation).
    High where the last ~1 s looks like itself, the next ~1 s looks like itself, and the two look unlike each other.
    Repeating exercise motion looks like itself, so it does not fire; a new exercise or caption does."""
    f = feat - feat.mean(0)
    f /= np.linalg.norm(f, axis=1, keepdims=True) + 1e-9
    S = f @ f.T
    g = np.exp(-0.5 * (np.arange(-L, L) + 0.5) ** 2 / (L / 2) ** 2)
    K = np.outer(g, g) * np.sign(np.outer(np.arange(-L, L) + 0.5, np.arange(-L, L) + 0.5))
    n = len(f); nov = np.zeros(n)
    for i in range(L, n - L):
        nov[i] = (S[i - L:i + L, i - L:i + L] * K).sum()
    med = np.median(nov[L:n - L]); mad = np.median(np.abs(nov[L:n - L] - med)) * 1.4826 + 1e-9
    return (nov - med) / mad


def small(a, rows):  # 4x4 block means -> feature vector
    x = a[:, rows, :, :]
    h, w = x.shape[1] // 4 * 4, x.shape[2] // 4 * 4
    return x[:, :h, :w].reshape(len(x), h // 4, 4, w // 4, 4, 3).mean((2, 4)).reshape(len(x), -1)


def run(method, p, v):
    a = v["frames"]
    if method == "M0 ffmpeg scene score":
        ts, sc = v["ff"]; return [t for t in peaks(sc, p, 1.5, fs=1.0 / np.median(np.diff(ts)))] if False else \
            sorted(t for t in _pk_t(ts, sc, p, 1.5))
    d = np.abs(np.diff(a, axis=0)).mean((1, 2, 3)); d = np.r_[0, d]
    if method == "M1 frame diff":
        return peaks(d, p, 1.5)
    if method == "M2 adaptive diff":
        w = 8; r = np.zeros(len(d))
        for i in range(len(d)):
            lo, hi = max(0, i - w), min(len(d), i + w + 1)
            ctx = np.r_[d[lo:i], d[i + 1:hi]]
            r[i] = d[i] / (ctx.mean() + 0.5) if d[i] > 1.0 else 0
        return peaks(r, p, 1.5)
    if method == "M3 caption band":
        k, band = 6, a[:, :BAND]; s = np.zeros(len(a))
        for i in range(k, len(a) - k):
            s[i] = np.abs(np.median(band[i - k:i], 0) - np.median(band[i:i + k], 0)).mean()
        return peaks(s, p, 2.0)
    if method == "M5 novelty (whole frame)":
        return peaks(foote(small(a, slice(0, 112))), p, 2.0)
    if method == "M6 novelty (body + caption)":
        zb, zc = foote(small(a, slice(BAND, 112))), foote(small(a, slice(0, BAND)))
        return peaks(np.maximum(zb, zc), p, 2.0)


def _pk_t(ts, sc, thr, md):
    taken = []
    for i in np.argsort(-sc):
        if sc[i] < thr: break
        if all(abs(ts[i] - ts[j]) >= md for j in taken): taken.append(i)
    return [ts[i] for i in taken]


def f1(det, truth):
    un = list(det); tp = 0
    for t in truth:
        c = [d for d in un if abs(d - t) <= TOL]
        if c:
            un.remove(min(c, key=lambda d: abs(d - t))); tp += 1
    fp, fn = len(det) - tp, len(truth) - tp
    return (2 * tp / (2 * tp + fp + fn)) if (2 * tp + fp + fn) else 1.0, tp, fp, fn


GRID = {"M0 ffmpeg scene score": [0.02, 0.05, 0.1, 0.2, 0.3, 0.5], "M1 frame diff": [1.5, 2, 3, 4, 6, 8],
        "M2 adaptive diff": [1.5, 2, 3, 4, 6], "M3 caption band": [1.5, 3, 5, 8],
        "M5 novelty (whole frame)": [1, 2, 3, 4, 6, 8], "M6 novelty (body + caption)": [1, 2, 3, 4, 6, 8]}

vids = {}
for c in CASES:
    for s in range(5):
        p = f"{c}{s}.mp4"
        vids[(c, s)] = {"frames": load(p), "ff": ffmpeg_scores(p), "truth": json.load(open(p + ".json"))["truth"]}

print(f"{'method':30s} {'param':>6s} {'train F1':>8s} | " + "  ".join(f"{c:>5s}" for c in CASES) + " |  test F1  (precision/recall)")
for m, grid in GRID.items():
    best = max(grid, key=lambda g: np.mean([f1(run(m, g, vids[(c, s)]), vids[(c, s)]["truth"])[0] for c in CASES for s in (0, 1)]))
    tr = np.mean([f1(run(m, best, vids[(c, s)]), vids[(c, s)]["truth"])[0] for c in CASES for s in (0, 1)])
    per, TP, FP, FN = [], 0, 0, 0
    for c in CASES:
        fs = []
        for s in (2, 3, 4):  # three held-out videos per case
            v = vids[(c, s)]; f, tp, fp, fn = f1(run(m, best, v), v["truth"]); fs.append(f); TP += tp; FP += fp; FN += fn
        per.append(np.mean(fs))
    print(f"{m:30s} {best:>6} {tr:8.2f} | " + "  ".join(f"{x:5.2f}" for x in per) + f" |  {np.mean(per):.2f}   ({TP/(TP+FP+1e-9):.2f}/{TP/(TP+FN):.2f})")

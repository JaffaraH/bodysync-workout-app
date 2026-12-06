"""Short clips: does the method still find 1.5-2 s moves, and stay quiet on single-move videos?
Multi-scale novelty = Foote kernels of several widths on body and caption regions, max of robust z-scores."""
import json, sys
import numpy as np
import trial_lib as T

CASES = ["S1", "S2", "S3", "S4", "S5", "S6"]
TOL = 0.5

def detect(v, thr, scales, md):
    a = v["frames"]
    zs = []
    for L in scales:
        zs.append(T.foote(T.small(a, slice(T.BAND, 112)), L))
        zs.append(T.foote(T.small(a, slice(0, T.BAND)), L))
    z = np.max(zs, 0)
    # a single-move video has no real change: demand the best peak clear a floor before reporting anything
    return T.peaks(z, thr, md, fs=T.FA)

def score(det, truth):
    un = list(det); tp = 0
    for t in truth:
        c = [d for d in un if abs(d - t) <= TOL]
        if c: un.remove(min(c, key=lambda d: abs(d - t))); tp += 1
    return tp, len(det) - tp, len(truth) - tp

vids = {(c, s): {"frames": T.load(f"{c}{s}.mp4"), "truth": json.load(open(f"{c}{s}.mp4.json"))["truth"]} for c in CASES for s in range(5)}
print("scales      min_gap thr | " + "  ".join(CASES) + " | overall P/R   (held-out seeds 2-4; thr tuned on 0-1)")
for scales in [(8,), (4,), (4, 8), (3, 5, 8)]:
    for md in (1.0, 1.4):
        best = None
        for thr in (2, 3, 4, 6, 8, 12):
            tp = fp = fn = 0
            for c in CASES:
                for s in (0, 1):
                    a, b, d = score(detect(vids[(c, s)], thr, scales, md), vids[(c, s)]["truth"]); tp += a; fp += b; fn += d
            f = 2 * tp / (2 * tp + fp + fn)
            if best is None or f > best[0]: best = (f, thr)
        thr = best[1]; per = []; TP = FP = FN = 0
        for c in CASES:
            tp = fp = fn = 0
            for s in (2, 3, 4):
                a, b, d = score(detect(vids[(c, s)], thr, scales, md), vids[(c, s)]["truth"]); tp += a; fp += b; fn += d
            TP += tp; FP += fp; FN += fn
            per.append(f"{tp}/{tp+fn}+{fp}")
        print(f"{str(scales):12s}{md:5} {thr:4} | " + " ".join(f"{x:>6s}" for x in per) + f" | {TP/(TP+FP+1e-9):.2f}/{TP/(TP+FN):.2f}")

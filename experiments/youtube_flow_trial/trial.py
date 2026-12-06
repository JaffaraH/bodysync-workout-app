"""Which way of finding the workout moves in a talking YouTube video is best for the person? A simulation, then a decision.

Model of one video (10 min): the instructor talks, then demonstrates 3 to 8 moves. Each move is on screen for T seconds
(20-60, random), moves are separated by 20-90 s of talking. The person taps with human delay. Methods are scored on:
  taps       how many taps the person makes
  watch      seconds of video the person must watch (speed x2 halves it, but taps get twice as sloppy in video time)
  good       share of moves whose saved loop is a CLEAN demo: >= 5 s long (one full rep), >= 90% inside the true move (no talking)
  clip_s     average length of the loop in seconds
No AI and no video access is simulated: the person is the detector. Run: .venv/bin/python experiments/youtube_flow_trial/trial.py
"""
import random

import numpy as np

REACT = 0.8   # seconds of human tap delay (typical), standard deviation 0.5; doubles at 2x speed (in video seconds)


def video(rng):
    t, moves = rng.uniform(40, 120), []                       # intro talk
    for _ in range(rng.randint(3, 8)):
        T = rng.uniform(20, 60)
        moves.append((t, t + T))
        t += T + rng.uniform(20, 90)
    return moves, t


def score(true, saved):
    ok = 0
    for (a, b), (s, e) in zip(true, saved):
        inside = max(0, min(b, e) - max(a, s))
        if e - s >= 5 and inside / (e - s) >= 0.9:
            ok += 1
    return ok / len(true)


def run(method, rng):
    true, length = video(rng)
    speed = 2 if "2x" in method else 1
    jit = lambda: abs(rng.gauss(REACT, 0.5)) * speed       # tap lands LATE by this many video-seconds
    saved, taps = [], 0
    for a, b in true:
        if method.startswith("pair"):                      # tap at start and at end
            s, e = a + jit(), b + jit()                    # both late: the end may include a little talking
            taps += 2
        elif method.startswith("one-tap 30"):              # one tap, loop the next 30 s
            s = a + jit(); e = s + 30; taps += 1
        elif method.startswith("one-tap 10"):              # one tap, loop the next 10 s
            s = a + jit(); e = s + 10; taps += 1
        elif method.startswith("chapters"):                # description chapters: exact if the video has them (60%), else nothing
            if rng.random() < 0.6:
                s, e = a, b
            else:
                continue
            taps += 0
        saved.append((s, e))
    if method.startswith("chapters"):
        true = [(a, b) for (a, b) in true][: len(saved)] or true
        found = len(saved) / max(1, len(true))
    else:
        found = 1.0
    watch = (sum(b - a for a, b in true) + 25 * len(true)) / speed if not method.startswith("chapters") else 0
    # the person only needs to watch the demos and a little talk before them (25 s per move), not the whole video
    return dict(taps=taps, watch=watch, good=score(true, saved) * found if saved else 0.0,
                clip=np.mean([e - s for s, e in saved]) if saved else 0)


METHODS = ["chapters (paste once)", "pair-tap 1x", "pair-tap 2x", "one-tap 30s 2x", "one-tap 10s 2x", "one-tap 10s 1x"]
rows = {}
for m in METHODS:
    rng = random.Random(7)
    res = [run(m, rng) for _ in range(2000)]
    rows[m] = {k: float(np.mean([r[k] for r in res])) for k in res[0]}
print(f"{'method':24s} {'taps':>5s} {'watch s':>8s} {'clean demos':>12s} {'clip s':>7s}")
for m, r in rows.items():
    print(f"{m:24s} {r['taps']:5.1f} {r['watch']:8.0f} {r['good']:12.0%} {r['clip']:7.0f}")

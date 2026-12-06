# Segment trial: cutting a fast workout video into moves, without AI

Experiment behind the import feature (PROJECT_STATE.md: IMP-01, IMP-04). Not part of the app.

- `gen.py` makes 30 synthetic "fast workout reel" videos with known cut points (6 situations x 5 seeds).
- `trial.py` runs six methods on them; each method's one setting is tuned on seeds 0-1 and scored on seeds 2-4.
- Needs `ffmpeg`, `numpy`, `Pillow`. Run: `cd experiments/segment_trial && ../../.venv/bin/python gen.py && ../../.venv/bin/python trial.py`
  (the videos are written next to the scripts; they are git-ignored by the pattern below, delete them any time).

## Result (held-out F1, 1.00 is perfect; cut within 0.6 s counts as found)
| Method | Easy: new scene | Same room, new move | Motion only, no caption | Noisy phone video | Caption change only | All |
|---|---|---|---|---|---|---|
| ffmpeg scene score (what simple tools do) | 1.00 | 1.00 | 0.71 | 0.31 | 0.44 | 0.74 |
| Frame-to-frame difference | 0.90 | 0.86 | 0.54 | 0.39 | 0.40 | 0.67 |
| Adaptive frame difference | 1.00 | 0.93 | 0.50 | 0.32 | 0.55 | 0.72 |
| Caption-area change only | 1.00 | 1.00 | 0.00 | 0.29 | 1.00 | 0.72 |
| Novelty on a self-similarity matrix (whole frame) | 1.00 | 0.89 | 0.85 | 0.78 | 0.73 | 0.87 |
| **Same, body and caption area scored separately** | 0.95 | 0.96 | 0.89 | 0.74 | 0.92 | **0.91** |

Why it wins: a cut detector asks "did this frame differ from the last one?", which fires on every rep of a fast
exercise and misses a new move in the same room. The novelty method asks "does the next second look like the
previous second, in a sustained way?", so repeating motion is ignored and a changed move or caption is found
(Foote 2000, a classic audio/video segmentation method; no learned model).

## Limits (read before trusting it)
- The videos are drawn stick figures, not real people. Real reels have camera motion, music-timed cuts and
  overlays. It must be re-run on real footage the owner provides before the numbers mean anything for the app.
- Six situations only; settings were tuned on synthetic data.
- Automatic cuts are suggestions: the person must always be able to move, add and remove them.

## Short clips and single-move videos (`gen_short.py`, `trial_short.py`)
Analysis at 12 fps, held-out seeds 2-4, threshold tuned on seeds 0-1. Cells are found/true + false alarms.

| Case | What it is | Found |
|---|---|---|
| S1 | 1.5 s moves x10, captions | 27/27 +0 |
| S2 | 1.5 s moves x10, **no caption** | 12/27 +1 (weak) |
| S3 | 2 s moves x3 (6 s clip), captions | 6/6 +0 |
| S4 | one 10 s move, caption never changes | 0 cuts (correct) |
| S5 | one 5 s move, no caption | 0 cuts (correct) |
| S6 | 2 s moves, same motion, caption-only change | 15/15 +0 |

Best setting: one kernel width (8 frames at 12 fps), minimum gap 1.0 s. Mixing several widths did not help
(more false alarms, or fewer finds). What is caught: a sustained change in how the picture looks (body shape or
motion pattern) or in the caption area. What is not understood: what the words say. Weak spot: moves of
about 1.5 s with no caption and no change of scene; the person adds those cut points by hand.

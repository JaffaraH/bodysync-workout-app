"""Make synthetic 'fast workout reel' test videos with KNOWN cut points (ground truth), to trial segmentation methods.
10 exercises x 4 s = 40 s, 180x320, 24 fps, encoded lossy (h264) so compression artefacts are real.
Cases (hardest last):
  A hard cut      : new background colour + new exercise + new caption each segment
  B same room     : same background, different exercise motion, caption changes
  C no caption    : same room, motion changes only
  D dissolve      : 0.6 s cross-fade between backgrounds
  E noisy         : B plus camera shake, brightness flicker, sensor noise
  F caption only  : SAME motion every segment, only the caption changes (e.g. 'LEFT SIDE' -> 'RIGHT SIDE')
"""
import json, math, random, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H, FPS, SEG, N = 180, 320, 24, 4.0, 10
NAMES = ["SQUAT", "PUSH-UP", "JACKS", "LUNGE", "PLANK", "CRUNCH", "BURPEE", "CLIMBER", "DIP", "BRIDGE"]
try:
    FONT = ImageFont.load_default(22)
except TypeError:
    FONT = ImageFont.load_default()


def pose(kind, t):
    """Joint offsets for an exercise: every kind has its own periodic motion (period, which joints move, how far)."""
    p = 0.7 + 0.12 * (kind % 5)
    s = math.sin(2 * math.pi * t / p)
    rng = random.Random(kind)
    amp = [rng.uniform(5, 28) for _ in range(3)]
    mix = [(kind * 7 + i * 3) % 4 for i in range(3)]
    return {"dy": amp[0] * s * (mix[0] > 0), "arm": (0.4 + 1.2 * ((s + 1) / 2)) * (mix[1] > 0) + 0.3 * (kind % 3),
            "leg": 8 + amp[2] * (s + 1) / 2 * (mix[2] > 0) + 4 * (kind % 4)}


def person(d, kind, t, cx=90, base=215):
    q = pose(kind, t)
    head_y = 120 + q["dy"] + (40 if kind % 5 == 4 else 0)
    d.ellipse([cx - 14, head_y - 14, cx + 14, head_y + 14], fill=(235, 200, 170))
    hip = (cx, head_y + 70)
    d.line([cx, head_y + 14, *hip], fill=(70, 120, 220), width=9)
    for sgn in (-1, 1):
        ang = q["arm"] * sgn
        d.line([cx, head_y + 24, cx + sgn * 38 * math.cos(ang), head_y + 24 + 38 * math.sin(abs(ang)) + 8], fill=(235, 200, 170), width=6)
        d.line([*hip, hip[0] + sgn * q["leg"], base], fill=(40, 40, 90), width=8)


def make(case, seed, path):
    rng = random.Random(seed * 100 + ord(case))
    order = list(range(N)); rng.shuffle(order)
    cols = [tuple(rng.randint(30, 200) for _ in range(3)) for _ in range(N)]
    base_bg = (60, 70, 80)
    truth = [round(SEG * i, 2) for i in range(1, N)]
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
           "-i", "-", "-c:v", "libx264", "-crf", "30", "-pix_fmt", "yuv420p", path]
    pr = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    total = int(SEG * N * FPS)
    for f in range(total):
        t = f / FPS
        seg = min(int(t // SEG), N - 1)
        lt = t - seg * SEG
        kind = order[seg] if case != "F" else order[0]
        bg = cols[seg] if case == "A" else base_bg
        if case == "D":  # cross-fade backgrounds over the last 0.6 s of a segment
            nxt = cols[min(seg + 1, N - 1)]
            a = max(0.0, (lt - (SEG - 0.6)) / 0.6)
            bg = tuple(int(c0 * (1 - a) + c1 * a) for c0, c1 in zip(cols[seg], nxt))
            seg_kind_t = t
        im = Image.new("RGB", (W, H), bg)
        d = ImageDraw.Draw(im)
        person(d, kind, t)
        if case != "C":
            label = f"{seg + 1}. {NAMES[order[seg]]}" if case != "F" else f"{seg + 1}. SQUAT {'LEFT' if seg % 2 == 0 else 'RIGHT'}"
            d.text((10, 14), label, fill=(255, 255, 255), font=FONT, stroke_width=2, stroke_fill=(0, 0, 0))
        arr = np.asarray(im).astype(np.float32)
        if case == "E":
            arr = np.roll(arr, (rng.randint(-3, 3), rng.randint(-3, 3)), (0, 1))
            arr = arr * (1 + 0.12 * math.sin(f / 5) + rng.uniform(-0.04, 0.04)) + np.random.default_rng(f).normal(0, 6, arr.shape)
        pr.stdin.write(np.clip(arr, 0, 255).astype(np.uint8).tobytes())
    pr.stdin.close(); pr.wait()
    json.dump({"truth": truth}, open(path + ".json", "w"))


if __name__ == "__main__":
    for case in "ABCDEF":
        for seed in range(3):
            make(case, seed, f"{case}{seed}.mp4")
    print("made", len(list(__import__('pathlib').Path('.').glob('*.mp4'))), "videos")

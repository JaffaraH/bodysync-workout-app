"""Short-clip and single-move cases for the segmentation trial (reuses gen.py's stick-figure maker).
  S1 1.5 s moves x10 with captions     S2 1.5 s moves x10, no captions
  S3 2 s moves x3 (a 6 s clip)         S4 one 10 s move, caption never changes (answer: NO cuts)
  S5 one 5 s move, no caption (NO cuts) S6 2 s moves x6, same motion, only the caption changes
"""
import gen
CASES = {"S1": ("B", 1.5, 10), "S2": ("C", 1.5, 10), "S3": ("B", 2.0, 3), "S4": ("B", 10.0, 1), "S5": ("C", 5.0, 1), "S6": ("F", 2.0, 6)}
if __name__ == "__main__":
    for name, (case, seg, n) in CASES.items():
        gen.SEG, gen.N = seg, n
        for seed in range(5):
            gen.make(case, seed, f"{name}{seed}.mp4")
    print("made short clips")

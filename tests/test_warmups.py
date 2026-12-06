"""Which warm-up is offered: the person's own playlists first, the built-in list only when unsure."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import warmups as w  # noqa: E402

# The owner's setup: a "Warm-ups" folder with one playlist per area.
mine = ["Upper warm-up", "Lower warm-up", "Shoulder warm-up", "Leg day", "Push day"]
folder = {"Upper warm-up": "Warm-ups", "Lower warm-up": "Warm-ups", "Shoulder warm-up": "Warm-ups"}.get
f = lambda p: folder(p, "")  # noqa: E731

assert w.pick(mine, f, "warmup", "lower") == "Lower warm-up"
assert w.pick(mine, f, "warmup", "upper") == "Upper warm-up"          # not "Shoulder warm-up": first exact match by order
assert w.pick(mine, f, "warmup", "full") is None                       # nothing says full: built-in, never a guess
# "warm" must not match inside another word, and "arm" must not match "warm"
assert w.area_of("Warm-ups") == set() and w.area_of("Arm day") == {"upper"}
assert not w.looks_like("Leg day", "", "warmup") and not w.looks_like("Push day", "", "warmup")
# non-warm-up playlists are never picked, even when they name the area
assert w.pick(["Leg day", "Upper body"], lambda p: "", "warmup", "lower") is None
# the folder alone can make a playlist a warm-up; one such playlist with no area is "the" warm-up
assert w.pick(["Morning", "Leg day"], {"Morning": "Warm-ups"}.get and (lambda p: "Warm-ups" if p == "Morning" else ""), "warmup", "lower") == "Morning"
# but two area-less ones are ambiguous: built-in
assert w.pick(["A", "B"], lambda p: "Warm-ups", "warmup", "lower") is None
# one for another area only (upper) is not offered for a lower day
assert w.pick(["Upper warm-up"], lambda p: "", "warmup", "lower") is None
# a remembered choice wins, but only while it still exists
assert w.pick(mine, f, "warmup", "lower", remembered="Leg day") == "Leg day"
assert w.pick(mine, f, "warmup", "lower", remembered="Deleted one") == "Lower warm-up"
# cool-down uses its own words
cool = ["Lower cool down", "Upper stretch", "Lower warm-up"]
assert w.pick(cool, lambda p: "", "cooldown", "lower") == "Lower cool down"
assert w.pick(cool, lambda p: "", "cooldown", "upper") == "Upper stretch"
# the change list: warm-up-looking first (area match first), then everything else, nothing twice, nothing lost
fit, rest = w.candidates(mine, f, "warmup", "lower")
assert fit[0] == "Lower warm-up" and set(fit) == {"Upper warm-up", "Lower warm-up", "Shoulder warm-up"}
assert set(fit) | set(rest) == set(mine) and not set(fit) & set(rest)
# break it: empty, odd names, none at all
assert w.pick([], f, "warmup", "lower") is None
assert w.candidates([], f, "warmup", "lower") == ([], [])
assert w.pick(["", "   ", "​"], lambda p: "", "warmup", "lower") is None
assert w.pick(["<b>Lower warm-up</b>"], lambda p: "", "warmup", "lower") == "<b>Lower warm-up</b>"  # shown escaped by the UI
assert w.pick(["LOWER WARM-UP"], lambda p: "", "warmup", "lower") == "LOWER WARM-UP"
# minutes: reps and holds, never zero, tolerates missing numbers
assert w.minutes([(1, 10, False)] * 4) == 3 and w.minutes([(1, 30, True)] * 4) == 3
assert w.minutes([]) == 1 and w.minutes([(None, None, False)]) >= 1
print("test_warmups: all passed")

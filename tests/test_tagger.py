"""Tagging imported moves with the app's own vocabulary, whatever the source."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import tagger as tg  # noqa: E402

LIB = [{"name": "Seated cable rows", "primaryMuscles": ["middle back"], "equipment": "cable"},
       {"name": "Standing calf raises", "primaryMuscles": ["calves"], "equipment": "machine"},
       {"name": "Pushups", "primaryMuscles": ["chest"], "equipment": "body only"}]

t = tg.tag("Seated Cable Row", library=LIB)                      # near-identical library name -> copy its tags
assert (t["muscle"], t["equipment"], t["how"], t["region"]) == ("middle back", "cable", "like", "upper") and t["like"]
t = tg.tag("01 Base Platform Calf Raise", "Lower body/Calves", LIB)   # a brand page's own label and name
assert t["muscle"] == "calves" and t["region"] == "lower"
assert tg.tag("Dumbbell Hammer Curl", library=[])["muscle"] == "biceps" and tg.tag("Dumbbell Hammer Curl")["equipment"] == "dumbbell"
assert tg.tag("Banded glute bridge")["muscle"] == "glutes" and tg.tag("Banded glute bridge")["equipment"] == "bands"
assert tg.tag("Mountain climbers")["muscle"] == "abdominals" and tg.tag("Plank")["region"] == "core"
assert {k: v for k, v in tg.tag("Move 0:04").items() if k in ("muscle", "equipment", "region", "how", "like")} == {"muscle": "", "equipment": "body only", "region": "", "how": "none", "like": ""}  # nothing to go on
assert tg.tag("Move 0:04", "Lower body")["muscle"] == "quadriceps"      # only a region label: a sensible default, still editable
assert tg.tag("", "")["how"] == "none" and tg.tag(None, None)["muscle"] == ""   # never raises
# every muscle it can give is one the library uses
import exercise_data as ed  # noqa: E402
lib = {m for e in ed.load_exercises() for m in e.get("primaryMuscles", [])}
assert set(tg.MUSCLE_WORDS.values()) | set(tg.REGION_WORDS.values()) <= lib, set(tg.MUSCLE_WORDS.values()) - lib
assert set(tg.REGION_OF) == lib
# searching: name or personal tag; region from the muscle; tags are case-blind
a = {"name": "Base Calf Raise", "primaryMuscles": ["calves"], "tags": ["Warm-up", "home"]}
b = {"name": "Pushups", "primaryMuscles": ["chest"]}
assert tg.regions_of(a) == {"lower"} and tg.regions_of({"primaryMuscles": ["abdominals", "chest"]}) == {"core", "upper"}
assert tg.match(a, ["calf"]) and tg.match(a, ["warm"]) and not tg.match(b, ["warm"])        # words also match tags
assert tg.match(a, [], ["lower"]) and not tg.match(b, [], ["lower"]) and tg.match(b, [], ["lower", "upper"])
assert tg.match(a, [], [], ["warm-up"]) and not tg.match(b, [], [], ["warm-up"]) and tg.match(b, [], [], [])
assert not tg.match(a, ["calf", "nope"]) and tg.match({"name": "X"}, [], [], [])               # no muscles/tags never crashes
# held moves count in seconds; moving planks do not
for n in ["plank hold", "Plank", "forearm plank", "Wall sit", "Dead hang", "L-sit hold", "Plank jacks", "plank to push-up",
          "Plank shoulder taps", "Knee push-ups", "Squat", "Mountain climbers", "", None]:
    want = n in ("plank hold", "Plank", "forearm plank", "Wall sit", "Dead hang", "L-sit hold")
    assert tg.is_hold(n) == want, (n, tg.is_hold(n))



# --- why: the reasons shown under "Tags" ---------------------------------------------------------------------
import exercise_data as _ed  # noqa: E402
_lib = _ed.load_exercises()
_t = tg.tag("plank hold", "", _lib)
assert tg.why(_t)[0] == '"plank" in the name points to abdominals.' and "body only" in tg.why(_t)[1]
_t = tg.tag("Banded glute bridge", "", _lib)
assert tg.why(_t) == ('"glute" in the name points to glutes.', '"band" in the name means bands.')
_t = tg.tag("Move 0:06", "", _lib)
assert "left for you to pick" in tg.why(_t)[0] and tg.why(_t)[1].startswith("No equipment")
_t = tg.tag("stretch", "Lower body", _lib)       # only the source's label says anything: say so
assert "page or video label" in tg.why(_t)[0]
_t = tg.tag("Goblet squat", "", _lib)             # a close library match: muscle and equipment are borrowed, and said
assert _t["how"] == "like" and "matches the library move" in tg.why(_t)[0]
_t = tg.tag("Calf raise", "", _lib)               # a loose match must not lend its equipment ("... On A Dumbbell")
assert _t["equipment"] == "body only", _t
# every result of tag() can be explained, whatever the input (nothing raises, two plain sentences come back)
for _n, _h in [("", ""), (None, None), ("x" * 500, ""), ("<b>squat</b>", "Legs"), ("12345", "arms"), ("squat", "Lower body/Calves")]:
    _m, _e = tg.why(tg.tag(_n, _h, _lib))
    assert _m.endswith(".") and _e.endswith(".")

print("all passed")

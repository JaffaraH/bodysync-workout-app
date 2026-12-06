"""Interval plan built from your own rows: times, repeats, where you are, targets, saved plans, odd inputs."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import cardio as c  # noqa: E402

# --- typing a time the way people say it
assert c.parse_time("5") == 300 and c.parse_time("5m") == 300 and c.parse_time("1.5") == 90
assert c.parse_time("2:30") == 150 and c.parse_time("20s") == 20 and c.parse_time(" 1:00:00 ") == 3600 and c.parse_time(2) == 120
for bad in ("", None, "abc", "0", "-3", "1:2:3:4", "nan", "inf5", "5:xx", True, "--"):
    assert c.parse_time(bad) is None, bad
assert c.parse_time("999999") == c.MAX_SECONDS  # a typo cannot make a year-long timer

# --- your example: 5 walk, 5 run, 2 walk ... then shorter runs when tired
rows = [{"name": "Walk", "kind": "easy", "time": "5", "speed": 3.5, "incline": 8},
        {"name": "Run", "kind": "hard", "time": "5", "speed": 6, "incline": 1},
        {"name": "Walk", "kind": "easy", "time": "2", "speed": 3.5, "incline": 8},
        {"name": "Run", "kind": "hard", "time": "3", "speed": 6, "incline": 1},
        {"name": "Walk", "kind": "easy", "time": "1"}]
p = c.rows_to_plan(rows, 300, 600)
assert [s.name for s in p] == ["Warm up", "Walk", "Run", "Walk", "Run", "Walk", "Cool down"]
assert [s.part for s in p] == [0, 1, 2, 3, 4, 5, 0]
assert c.total(p) == 300 + 300 + 300 + 120 + 180 + 60 + 600
assert p[0].speed == 3.5 and p[0].incline == 0 and p[-1].speed == 3.5   # warm up and cool down at the first easy pace
assert c.pace(p[2]) == "6, 1% incline" and c.pace(p[5]) == "" and c.pace(None) == ""

# --- repeats, defaults, junk rows
r = c.rows_to_plan([{"time": "1", "times": 4}, {"time": "30s", "kind": "weird", "times": "x"}, {"time": "bad"}, "nope", None], 0, 0)
assert [s.part for s in r] == [1, 2, 3, 4, 5] and r[0].kind == "easy" and r[0].name == "Easy"
assert len(c.rows_to_plan([{"time": "1", "times": 10 ** 6}], 0, 0)) == c.MAX_TIMES
assert len(c.work_parts(c.rows_to_plan([{"time": "1", "times": 30}] * 10, 0, 0))) == c.MAX_PARTS
assert c.rows_to_plan([], 300, 300) == [] or all(s.part == 0 for s in c.rows_to_plan([], 300, 300))
assert c.rows_to_plan(None, 0, 0) == [] and c.rows_to_plan([{"time": "0"}], 0, 0) == []
assert c.rows_to_plan([{"time": "1", "speed": "fast", "incline": 999}], 0, 0)[0].incline == 40  # clamped, text speed -> 0
assert c.rows_to_plan([{"time": "1", "name": "x" * 99}], 0, 0)[0].name == "x" * 24

# --- where am I
q = c.rows_to_plan([{"time": "1:00", "name": "Walk"}, {"time": "30s", "kind": "hard", "name": "Run"}], 60, 0)
assert [s.secs for s in q] == [60, 60, 30]
assert c.where(q, 0) == (0, 60, False) and c.where(q, 59) == (0, 1, False) and c.where(q, 60) == (1, 60, False)
assert c.where(q, 120) == (2, 30, False) and c.where(q, 150) == (2, 0, True) and c.where(q, 10 ** 9)[2] is True
assert c.where([], 5) == (0, 0, True) and c.where(q, -10) == (0, 60, False) and c.where(q, None) == (0, 60, False)
assert c.parts_done(q, 0) == 0 and c.parts_done(q, 119) == 0 and c.parts_done(q, 120) == 1 and c.parts_done(q, 10 ** 9) == 2
assert c.parts_done([], 5) == 0
assert c.upcoming(q, 0).name == "Walk" and c.upcoming(q, 2) is None and c.upcoming(q, -5) is None

# --- the target: "60 minutes, 15 left"
assert c.left_to_fill(60, p) == (round(c.total(p) / 60, 1), round(60 - c.total(p) / 60, 1))
assert c.left_to_fill(0, p)[1] is None and c.left_to_fill("x", p)[1] is None and c.left_to_fill(None, [])[0] == 0

# --- beeps for the last three seconds: dun, dun, diin, even when a tick was skipped
assert c.countdown_beeps(3) == [3, 2, 1] and c.countdown_beeps(2) == [2, 1] and c.countdown_beeps(1) == [1]
assert c.countdown_beeps(4) == [] and c.countdown_beeps(0) == [] and c.countdown_beeps(-1) == []

# --- clocks and words
assert c.clock(65) == "1:05" and c.clock(-3) == "0:00" and c.clock(None) == "0:00"
assert c.short(20) == "20 s" and c.short(300) == "5 min" and c.short(150) == "2 min 30 s"

# --- presets build real plans; saved plans survive junk
for k, (_, v) in c.PRESETS.items():
    assert c.total(c.rows_to_plan(v["rows"], v["warm"], v["cool"])) > 0, k
saved = c.clean_saved({"My run": {"rows": [{"time": "5"}], "warm": "300", "cool": -4}, " ": {"rows": [{"time": "5"}]},
                       "Empty": {"rows": [{"time": "zzz"}]}, "Bad": 5})
assert list(saved) == ["My run"] and saved["My run"]["warm"] == 300 and saved["My run"]["cool"] == 0
assert c.clean_saved(None) == {} and c.clean_saved("x") == {} and c.clean_saved([1]) == {}
print("test_cardio: all passed")

# --- finishing: forgot to stop the timer, then type the real time (45, 60:00, 1:00:00)
assert c.finish_minutes("", 30, 0, 0) == (30, False)                       # no clock used: the default
assert c.finish_minutes("", 30, 20 * 60, 0) == (20, False)                 # the time on the clock
assert c.finish_minutes("", 30, 5 * 3600, 0) == (30, False)                # left running for 5 hours: not 300 minutes
assert c.finish_minutes("", 30, 2 * 3600, 3600) == (60, False)             # an hour past a 60 min plan: the plan's length
assert c.finish_minutes("45", 30, 5 * 3600, 0) == (45, False)              # typed wins
assert c.finish_minutes("60:00", 30) == (60, False) and c.finish_minutes("1:00:00", 30) == (60, False)
assert c.finish_minutes("90s", 30) == (2, False) and c.finish_minutes("0.2", 30) == (1, False)   # never below one minute
assert c.finish_minutes("abc", 30, 600) == (10, True) and c.finish_minutes("-5", 30) == (30, True)
assert c.finish_minutes("99999", 30) == (720, False)                      # capped at twelve hours
assert c.forgot_clock(4 * 3600) and not c.forgot_clock(3600) and c.forgot_clock(4000, 3000) and not c.forgot_clock(0, 3000)
print("test_cardio finish: all passed")

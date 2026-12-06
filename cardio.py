"""Interval walking and running: build a plan from your own parts, and say where you are in it. No screen code here.

A plan is a list of `Seg`: a name you gave it ("Run"), its kind (easy / hard / warm / cool, which only decides the colour and
the "easy or hard" wording), its seconds, and the speed and incline to set on the treadmill.
You describe it as ROWS, the way you would say it out loud:
    {"name": "Walk", "kind": "easy", "time": "5:00", "speed": 3.5, "incline": 8, "times": 1}
    {"name": "Run",  "kind": "hard", "time": "2:00", "speed": 6.0, "incline": 1, "times": 4}
`rows_to_plan` turns rows into the plan (warm up first, cool down last). `where(plan, elapsed)` says which part you are in
and how long is left, so the clock on screen is only "seconds in, ask where()". Everything is clamped: odd numbers
(0 rounds, negative time, text) never crash and never make a one-year timer.
"""
from collections import namedtuple

Seg = namedtuple("Seg", "name secs part kind speed incline")  # part: 1, 2, 3 ... for work parts; 0 for warm up / cool down
MAX_TIMES = 30         # one row repeated at most this many times
MAX_PARTS = 120        # a whole plan has at most this many work parts
MAX_SECONDS = 3 * 3600  # one part longer than three hours is a typo
KINDS = ("easy", "hard")
EASY, HARD, WARM, COOL = "easy", "hard", "warm", "cool"
WORK_KINDS = (EASY, HARD)


def parse_time(text, default=None, cap=None):
    """'5' or '5m' = 5 minutes, '1.5' = 90 seconds, '2:30' = 2 min 30 s, '20s' = 20 seconds. Anything else: `default`."""
    if isinstance(text, (int, float)) and not isinstance(text, bool):
        v = float(text) * 60  # a bare number is minutes
    else:
        t = str(text or "").strip().lower().replace(" ", "")
        if not t:
            return default
        try:
            if ":" in t:
                parts = t.split(":")
                if len(parts) > 3 or not all(p.isdigit() for p in parts):
                    return default
                v = 0
                for p in parts:
                    v = v * 60 + int(p)
            elif t.endswith("s"):
                v = float(t[:-1])
            elif t.endswith("m"):
                v = float(t[:-1]) * 60
            else:
                v = float(t) * 60
        except ValueError:
            return default
    if v != v or v <= 0:  # NaN or not positive
        return default
    return int(min(cap or MAX_SECONDS, round(v)))


def _num(v, low, high):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return 0.0
    return 0.0 if x != x else max(low, min(high, x))


def rows_to_plan(rows, warm_s=300, cool_s=300):
    """Rows (what the person typed) -> the plan. Rows with no valid time are skipped; `times` repeats a row."""
    plan = [Seg("Warm up", int(warm_s), 0, WARM, 0.0, 0.0)] if (warm_s or 0) > 0 else []
    part = 0
    first_speed = None
    for r in rows or []:
        if not isinstance(r, dict):
            continue
        secs = parse_time(r.get("time"))
        if secs is None:
            continue
        kind = str(r.get("kind") or "").strip().lower()
        kind = kind if kind in KINDS else EASY
        try:
            times = max(1, min(MAX_TIMES, int(r.get("times") or 1)))
        except (TypeError, ValueError):
            times = 1
        name = str(r.get("name") or "").strip()
        name = ("" if name.lower() == "nan" else name)[:24] or ("Hard" if kind == HARD else "Easy")
        sp, inc = _num(r.get("speed"), 0, 30), _num(r.get("incline"), 0, 40)
        first_speed = first_speed if first_speed is not None else (sp, inc)
        for _ in range(times):
            if part >= MAX_PARTS:
                break
            part += 1
            plan.append(Seg(name, secs, part, kind, sp, inc))
    if plan and plan[0].kind == WARM and first_speed:  # warming up and cooling down at your first (easy) pace
        plan[0] = plan[0]._replace(speed=first_speed[0], incline=0.0)
    if part and (cool_s or 0) > 0:
        plan.append(Seg("Cool down", int(cool_s), 0, COOL, first_speed[0] if first_speed else 0.0, 0.0))
    return plan


def _mmss(seconds):
    s = max(1, int(seconds))
    return f"{s // 60}:{s % 60:02d}"


def _paired(rounds, easy_s, hard_s, easy_pace, hard_pace, names):
    """Rows that alternate easy / hard, one pair per round. Each part is its own row, so any round can be edited later."""
    out = []
    for _ in range(max(1, min(int(rounds), MAX_TIMES))):
        out.append({"name": names[0], "kind": EASY, "time": _mmss(easy_s), "speed": easy_pace[0], "incline": easy_pace[1], "times": 1})
        out.append({"name": names[1], "kind": HARD, "time": _mmss(hard_s), "speed": hard_pace[0], "incline": hard_pace[1], "times": 1})
    return out


def total(plan):
    return sum(s.secs for s in plan)


def where(plan, elapsed):
    """(index, seconds_left_in_it, finished). When the plan is over: (last index, 0, True). Empty plan: (0, 0, True)."""
    if not plan:
        return 0, 0, True
    t = max(0, int(elapsed or 0))
    for i, s in enumerate(plan):
        if t < s.secs:
            return i, s.secs - t, False
        t -= s.secs
    return len(plan) - 1, 0, True


def work_parts(plan):
    return [s for s in plan if s.part]


def parts_done(plan, elapsed):
    """How many work parts are completely finished."""
    i, _, finished = where(plan, elapsed)
    if finished:
        return len(work_parts(plan))
    return sum(1 for s in plan[:i] if s.part)


def upcoming(plan, i):
    """The part after index i, or None at the end."""
    return plan[i + 1] if 0 <= i + 1 < len(plan) else None


def pace(seg, unit=""):
    """'6 mph, 3% incline' style text for a part ('' when none is set). `unit` is the person's speed unit."""
    if seg is None:
        return ""
    bits = []
    if seg.speed > 0:
        bits.append(f"{seg.speed:g}" + (f" {unit}" if unit else ""))
    if seg.incline > 0:
        bits.append(f"{seg.incline:g}% incline")
    return ", ".join(bits)


MAX_FINISH = 12 * 3600  # a walk or run longer than twelve hours is a forgotten timer


def forgot_clock(elapsed_s, plan_s=0):
    """True when the clock ran far longer than it could have been in use: past 3 hours, or 15 minutes past the plan."""
    return bool(elapsed_s and (elapsed_s > 3 * 3600 or (plan_s and elapsed_s > plan_s + 15 * 60)))


def finish_minutes(text, default_min, elapsed_s=0, plan_s=0):
    """What to log when you finish: (minutes, unreadable). `text` is what the person typed ('45', '60:00', '1:00:00').
    Blank gives the suggestion: the time on the clock, or when the clock was left running, the plan's length (or
    `default_min`). Text that can't be read also gives the suggestion, with unreadable=True so the screen can say so."""
    if forgot_clock(elapsed_s, plan_s):
        suggest = round(plan_s / 60) if plan_s else default_min
    else:
        suggest = round(elapsed_s / 60) if elapsed_s else default_min
    suggest = max(1, int(suggest or 1))
    if not str(text or "").strip():
        return suggest, False
    secs = parse_time(text, None, cap=MAX_FINISH)
    return (suggest, True) if secs is None else (max(1, round(secs / 60)), False)


def clock(seconds):
    s = max(0, int(seconds or 0))
    return f"{s // 60}:{s % 60:02d}"


def short(seconds):
    """'5 min' / '2 min 30 s' / '20 s' for a plain-words summary."""
    s = max(0, int(seconds or 0))
    if s < 60:
        return f"{s} s"
    return f"{s // 60} min" + (f" {s % 60} s" if s % 60 else "")


def left_to_fill(target_min, plan):
    """(planned_minutes, minutes_left_to_the_target). Target 0 or empty means no target: left is None."""
    planned = total(plan) / 60
    try:
        t = float(target_min or 0)
    except (TypeError, ValueError):
        t = 0
    return round(planned, 1), (round(t - planned, 1) if t > 0 else None)


def countdown_beeps(left):
    """Which seconds of a part get a beep: the last three, and only those that are still to come."""
    return [k for k in (3, 2, 1) if k <= left] if 0 < left <= 3 else []


# Ready-made plans (what the best interval apps lead with: one tap, then change any row).
PRESETS = {
    "walkrun": ("Walk and run", dict(rows=_paired(6, 120, 60, (3.5, 1), (5.5, 1), ("Walk", "Run")), warm=300, cool=300)),
    "climb": ("Incline climbs", dict(rows=_paired(5, 180, 120, (3.0, 2), (3.0, 12), ("Flat", "Climb")), warm=300, cool=300)),
    "sprint": ("Sprints 20/10", dict(rows=_paired(8, 10, 20, (3.0, 1), (7.0, 1), ("Rest", "Sprint")), warm=180, cool=180)),
}


def clean_saved(plans):
    """Saved plans from settings, tidied: {name: {"rows": [...], "warm": s, "cool": s}} with only usable entries."""
    out = {}
    for name, p in (plans or {}).items() if isinstance(plans, dict) else []:
        if not isinstance(p, dict) or not str(name).strip():
            continue
        rows = [r for r in (p.get("rows") or []) if isinstance(r, dict) and parse_time(r.get("time"))]
        if rows:
            out[str(name).strip()[:40]] = {"rows": rows, "warm": int(_num(p.get("warm"), 0, MAX_SECONDS)),
                                           "cool": int(_num(p.get("cool"), 0, MAX_SECONDS))}
    return out

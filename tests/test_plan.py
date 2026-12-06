"""Run with:  python tests/test_plan.py"""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import plan  # noqa: E402


def test_spread_matches_goal_and_leaves_a_day_between():
    for goal, days in plan.SPREAD.items():
        assert len(days) == goal and days == sorted(set(days)) and all(0 <= d <= 6 for d in days)
        if goal <= 3:  # beginners: a rest day between whole-body sessions
            assert all(b - a >= 2 for a, b in zip(days, days[1:])), days


def test_next_planned_wraps_into_next_week():
    p = {"0": "cur:a", "4": "cur:b"}
    assert plan.next_planned(p, after=0) == (4, "cur:b")
    assert plan.next_planned(p, after=4) == (0, "cur:a")
    assert plan.next_planned(p, after=5) == (0, "cur:a")
    assert plan.next_planned({}, after=1) is None


def test_next_planned_defaults_to_today():
    d = date.today().weekday()
    assert plan.next_planned({str(d): "cur:a"}) == (d, "cur:a")  # only today planned: next is a week away


def test_spaced_keeps_strength_days_apart():
    assert plan._spaced([0, 2, 4], 3) == [0, 2, 4]
    assert plan._spaced([0, 1, 2, 3, 4], 3) == [0, 2, 4]  # never back to back when avoidable
    assert plan._spaced([0, 1, 2, 3], 2) == [0, 3]
    assert plan._spaced([5], 1) == [5]


def test_every_goal_cites_verified_research():
    import research
    for gid, (_, _, rids) in plan.GOALS.items():
        assert rids, gid
        for rid in rids:
            e = research.get(rid)
            assert e and e["status"] != "unverified" and e["source"], (gid, rid)


def test_second_part_of_a_day():
    """Leg day then a walk: kept per day; a removed, repeated or rest choice is dropped, never crashes."""
    store = {"week_plan": {"1": "walk:brisk", "2": "cur:x"}}
    plan.session_data.settings = lambda u: store
    plan.session_data.save_settings = lambda u, **kw: store.update(kw)
    plan.options = lambda u: [("rest", "Rest"), ("walk:brisk", "Brisk walk"), ("walk:incline", "Incline"), ("cur:x", "X")]
    plan.save_then("u", {0: "walk:incline", 1: "walk:brisk", 2: "rest", 3: "", 4: None, 5: "gone:1"})
    assert store["week_then"] == {"0": "walk:incline", "1": "walk:brisk", "5": "gone:1"}  # only blanks are dropped on save
    assert plan.then_key("u", 0) is None             # day 0 has no main item: nothing to follow
    assert plan.then_key("u", 1) is None             # same as the main item
    store["week_then"]["2"] = "walk:incline"
    assert plan.then_key("u", 2) == "walk:incline"
    assert plan.then_key("u", 5) is None             # no longer exists
    store["week_then"] = None                        # missing or damaged settings
    assert plan.then_key("u", 2) is None


def test_then_options_put_walks_and_skills_first():
    opts = [("rest", "Rest"), ("rt:A", "A"), ("cur:x", "X"), ("sk:p", "P"), ("walk:brisk", "B"), ("walk:incline", "I")]
    assert plan.then_options(opts, "cur:x") == ["walk:brisk", "walk:incline", "sk:p", "rt:A"]
    assert plan.then_options([], "cur:x") == [] and "rest" not in plan.then_options(opts, "rest")


def test_sessions_two_a_day():
    """Morning: two skills. Afternoon: lower body + an interval walk. Saved, read back, cleaned, and old plans converted."""
    store = {}
    plan.session_data.settings = lambda u: store
    plan.session_data.save_settings = lambda u, **kw: store.update(kw)
    plan.options = lambda u: [("rest", "Rest"), ("sk:push", "Practise: Push-up"), ("sk:pull", "Practise: Pull-up"),
                              ("day:lower", "Lower body"), ("iv:Incline 30", "Interval: Incline 30"), ("walk:brisk", "Brisk walk")]
    by_day = {2: [{"when": "Afternoon", "items": ["day:lower", "iv:Incline 30"]},
                  {"when": "Morning", "items": ["sk:push", "sk:pull", "sk:push", "rest", "gone:x"]}],
              4: [{"when": "Sometime", "items": ["walk:brisk"]}], 5: [{"when": "Morning", "items": ["rest"]}], 6: "junk", 9: None}
    plan.save_sessions("u", by_day)
    got = plan.all_sessions("u")
    assert list(got) == [2, 4]                                              # empty and junk days are gone
    assert [s["when"] for s in got[2]] == ["Morning", "Afternoon"]          # in time-of-day order
    assert got[2][0]["items"] == ["sk:push", "sk:pull", "sk:push"]          # rest and unknown dropped; repeats kept
    assert got[4] == [{"when": "Anytime", "items": ["walk:brisk"]}]         # an unknown time becomes Anytime
    assert plan.get("u") == {"2": "sk:push", "4": "walk:brisk"}             # older screens still see one thing per day
    assert store["week_then"] == {} and store["week_skill"] == {}
    assert plan.day_title("u", 2) == "Morning: Practise: Push-up + Practise: Pull-up + Practise: Push-up  ·  Afternoon: Lower body + Interval: Incline 30".replace("Practise: ", "")
    assert plan.day_title("u", 4) == "Brisk walk" and plan.day_title("u", 0) == ""
    assert plan.day_items("u", 2)[-1] == ("Afternoon", "iv:Incline 30")
    # limits
    plan.save_sessions("u", {0: [{"when": "Morning", "items": ["walk:brisk"] * 20}] * 9})
    assert len(plan.sessions("u", 0)) == plan.MAX_SESSIONS and len(plan.sessions("u", 0)[0]["items"]) == plan.MAX_ITEMS
    # an old one-item-per-day plan is read as sessions, and a removed item disappears
    store.clear()
    store.update(week_plan={"1": "day:lower", "3": "walk:brisk", "5": "gone:x"}, week_then={"1": "iv:Incline 30"},
                 week_skill={"1": "sk:push"})
    assert plan.sessions("u", 1) == [{"when": "Anytime", "items": ["day:lower", "iv:Incline 30", "sk:push"]}]
    assert plan.get("u") == {"1": "day:lower", "3": "walk:brisk"}
    store.clear()
    assert plan.all_sessions("u") == {} and plan.get("u") == {}
    store["week_sessions"] = "damaged"
    assert plan.all_sessions("u") == {}


def test_save_and_swap_keep_sessions():
    store = {}
    plan.session_data.settings = lambda u: store
    plan.session_data.save_settings = lambda u, **kw: store.update(kw)
    plan.options = lambda u: [("rest", "Rest"), ("sk:push", "P"), ("day:lower", "L"), ("iv:A", "A"), ("walk:brisk", "B")]
    plan.save_sessions("u", {1: [{"when": "Morning", "items": ["sk:push"]}, {"when": "Evening", "items": ["day:lower", "iv:A"]}],
                             3: [{"when": "Anytime", "items": ["walk:brisk"]}]})
    plan.save("u", {"1": "walk:brisk", "3": "walk:brisk", "5": "day:lower"})   # a playlist put on Tuesday, Saturday new
    got = plan.all_sessions("u")
    assert got[1][0]["items"] == ["walk:brisk"] and got[1][1]["items"] == ["day:lower", "iv:A"]   # the evening session survived
    assert got[5] == [{"when": "Anytime", "items": ["day:lower"]}] and list(got) == [1, 3, 5]
    plan.swap_days("u", 1, 3)
    got = plan.all_sessions("u")
    assert len(got[3]) == 2 and got[1] == [{"when": "Anytime", "items": ["walk:brisk"]}]
    plan.swap_days("u", 3, 6)                                                  # swap with an empty day moves it
    got = plan.all_sessions("u")
    assert 3 not in got and len(got[6]) == 2
    d = {}
    plan.replace_item(d, 2, "iv:A", (0, 0)); assert d == {2: [{"when": "Anytime", "items": ["iv:A"]}]}   # nothing there: added
    plan.replace_item(d, 2, "sk:push", (0, 0)); assert d[2][0]["items"] == ["sk:push"]
    plan.replace_item(d, 2, "walk:brisk", (5, 5)); assert d[2][0]["items"] == ["sk:push", "walk:brisk"]   # bad place: appended
    assert plan.session_walk_minutes({1: [{"items": ["walk:brisk", "walk:incline", "sk:x"]}], 2: None, 3: "x"}) == 60
    assert plan.session_walk_minutes(None) == 0


def test_item_kinds_and_usual_order():
    """Every item has a kind (colour and order); the usual order puts warm-up, skill, strength, cardio, cool-down."""
    labels = {"sk:p": "Practise: Push-up", "walk:brisk": "Brisk walk", "iv:A": "Interval: A", "cur:x": "Lower body",
              "rt:w": "Hip warm-up", "rt:c": "Cool down stretch", "": ""}
    plan.label = lambda u, k: labels.get(k, k)
    kinds = {k: plan.item_kind("u", k) for k in labels if k}
    assert kinds == {"sk:p": "skill", "walk:brisk": "cardio", "iv:A": "cardio", "cur:x": "strength",
                     "rt:w": "warmup", "rt:c": "cooldown"}, kinds
    assert plan.usual_order("u", ["iv:A", "cur:x", "rt:c", "sk:p", "rt:w"]) == ["rt:w", "sk:p", "cur:x", "iv:A", "rt:c"]
    assert plan.usual_order("u", ["walk:brisk", "iv:A"]) == ["walk:brisk", "iv:A"]   # ties keep your order
    assert plan.usual_order("u", []) == []


def test_splits_cycle_their_playlists():
    plan.session_data.settings = lambda u: {}
    plan.session_data.lifts = lambda u: []
    assert plan._lift_keys("u", 4, "upper_lower") == ["cur:upper-home", "cur:lower-home"] * 2
    assert plan._lift_keys("u", 4, "ppl") == ["cur:push-gym", "cur:pull-gym", "cur:quads-gym", "cur:push-gym"]
    assert plan._lift_keys("u", 2, "nonsense")[0].startswith("cur:")   # an unknown split falls back to full body
    assert set(plan.SPLITS) == {"full", "upper_lower", "ppl"}
    import today
    ids = {w["id"] for w in today.curated()}
    for k, (_, _, cyc) in plan.SPLITS.items():
        for key in cyc or []:
            assert key.split(":")[1] in ids, (k, key)


def test_add_options_are_grouped():
    labels = {"walk:brisk": "Brisk walk", "iv:A": "Interval: A", "sk:p": "Practise: Push-up", "cur:x": "Lower body",
              "rt:w": "Hip routine (my playlist)", "rt:c": "Cool down stretch", "rt:z": "Mobility flow (my playlist)"}
    plan.label = lambda u, k: {"rt:w": "Hip warm-up"}.get(k, labels.get(k, k))
    opts = [("rest", "Rest")] + [(k, v) for k, v in labels.items()]
    keys, shown = plan.add_options("u", opts)
    assert "rest" not in keys and len(keys) == 7
    assert keys.index("walk:brisk") < keys.index("sk:p") < keys.index("rt:z") < keys.index("cur:x") < keys.index("rt:c")
    assert shown["rt:z"].startswith("Warm-up: ") and shown["rt:c"] == "Cool down stretch" and shown["cur:x"] == "Lower body"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok ", name)
    print("all passed")

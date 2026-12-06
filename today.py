"""Today: the home screen and the guided workout flow.

Flow (one decision per screen, nothing to configure):
    Today -> [When did you last train? (first time only)] -> Upper / Lower / Full body
          -> your lineup (4 lifts pre-picked, tap to swap) -> log sets -> finish (PR celebration)
"""
import html
import json
import time
import uuid
from datetime import datetime
from functools import lru_cache
from pathlib import Path

import streamlit as st

import cardio
import celebration
import formtips
import plan as week_plan
import research
import session_data
import skills_logic as sk
import targets
import training
import ui
import warmups
from exercise_data import exercise_gif, find_exercise, load_exercises, mini_url, prepare_minis, anim_url, thumb_url

LINEUP_SIZE = 4


@lru_cache(maxsize=1)
def curated():
    """Curated workouts (curated_workouts.json): each built from published guidance, cited via research ids."""
    return json.loads((Path(__file__).parent / "curated_workouts.json").read_text())["workouts"]
DAYS = [("upper", "Chest, back, shoulders, arms", "Upper body"), ("lower", "Legs and glutes", "Lower body"),
        ("full", "A bit of everything", "Full body"),
        ("custom", "Your playlists, saved exercises, or anything in the library", "Custom")]
WHEN_OPTIONS = {
    "This week": 3, "1-2 weeks ago": 10, "About a month ago": 30,
    "2-3 months ago": 75, "6+ months ago": 200,
}
TAG_TEXT = {"add": "Add weight", "reps": "Add a rep", "repeat": "Repeat", "ease": "Ease back in", "deload": "Lighter day", "start": "Starting point"}
TAG_BADGE = {
    "add": ":green-badge[Add weight]", "reps": ":blue-badge[Add a rep]", "repeat": ":gray-badge[Repeat]",
    "ease": ":orange-badge[Ease back in]", "deload": ":orange-badge[Lighter day]", "start": ":violet-badge[Starting point]",
}


def today_page(username, pages):
    summary = st.session_state.pop("t_summary", None)
    if summary:
        celebrate(username, summary, pages)

    lifts = session_data.lifts(username)
    phase = st.session_state.get("t_phase", "landing")
    if phase == "landing":
        phase = "day"
        st.session_state["t_phase"] = phase
    meant = st.session_state.pop("t_go", False) | st.session_state.pop("t_go_session", False)
    if st.session_state.get("_arrived") and not meant and phase not in ("landing", "day"):
        phase = "day"  # opened from the tab bar: always the Workouts page (the bottom bar returns to a live workout)
        st.session_state["t_phase"] = phase

    if phase == "session" and "sess" in st.session_state:
        session_view(username, pages)
    elif phase == "plan":
        plan_view(username, pages)
    elif phase == "walk":
        walk_view(username, pages)
    elif phase == "template" and st.session_state.get("t_tpl"):
        template_view(username, pages)
    elif phase == "lineup":
        lineup_view(username, pages)
    elif phase == "day":
        day_view(username, pages)
    else:
        when_view(pages)


def _go(phase, **extra):
    st.session_state.update(t_phase=phase, **extra)
    ui.to_top()


# --- step: when did you last train (only if there's no history) ---------------------
def when_view(pages):
    if st.button("Back", icon=":material/arrow_back:", key="wk_back_home"):
        st.switch_page(pages["home"])
    st.title("When did you last work out?")
    st.caption("One tap. It helps us start at a sensible weight instead of guessing.")
    for label, days in WHEN_OPTIONS.items():
        st.button(label, on_click=_go, args=("day",), kwargs={"t_days_off": days}, key=f"when_{days}")


# --- step: upper / lower / full ---------------------------------------------------------
def _global_days_off(sets):
    sessions = training.group_sessions(sets)
    if sessions:
        return training.days_since(sessions[0]["performed_at"])
    return st.session_state.get("t_days_off", 0)


def _minutes(exercises):
    """About how long: ~40 s per set plus its rest (rest lengths from research.json), rounded to 5 min."""
    secs = sum(sets * (40 + rest_seconds(name)) for name, sets in exercises)
    return max(10, int(round(secs / 300.0)) * 5)


def workout_minutes(w):
    """About how long a ready-made workout takes: lifts as in _minutes; holds are the hold (both sides when the
    stretch is one-sided) plus about 15 seconds to change position, with no lifting rest."""
    lifts = [(e[0], e[1]) for e in w["exercises"] if e[4:] != ["hold"]]
    hold_secs = sum(e[1] * (e[2] * (2 if _per_side(e[0]) else 1) + 15) for e in w["exercises"] if e[4:] == ["hold"])
    secs = sum(sets * (40 + rest_seconds(name)) for name, sets in lifts) + hold_secs
    return max(5, int(round(secs / 300.0)) * 5)


def day_view(username, pages):
    """Workouts: explore only, the same for everyone. Your own things (plan, playlists, lifts) live in Library."""
    if st.session_state.get("t_light"):
        st.info("Lighter session: about half the sets at a slightly lighter weight. It still counts as a workout day.",
                icon=":material/spa:")
        if st.button("Do the full session instead", key="wk_not_light", type="tertiary"):
            st.session_state.pop("t_light", None)
            st.rerun()
    opened, _ = ui.tap_row("cardio", "timer", "Interval timer", "Walk or run in rounds. A beep counts down each change.", icon=True)
    if opened:  # cardio is its own thing: no list of moves, just the timer
        st.session_state.update(t_phase="walk", t_walk="intervals")
        ui.to_workout(pages)
    _curated_list()


def from_lifts(username, pages):
    """Upper / Lower / Full / Custom built from the lifts you track (shown in Library > Lifts)."""
    lifts = session_data.lifts(username)
    sets = training.strength_sets(session_data.all_sets(username))
    sessions = training.group_sessions(sets)
    last_day = sessions[0]["day_type"] if sessions else None
    suggested = training.suggest_split(
        last_day, any(l["day_type"] == "upper" for l in lifts), any(l["day_type"] == "lower" for l in lifts)
    )
    cover = {"upper": "Barbell Bench Press - Medium Grip", "lower": "Barbell Squat", "full": "Barbell Deadlift"}
    for key, desc, label in DAYS:
        with st.container(key=f"keep-day-{key}"):
            pic, text, act = st.columns([1, 5, 2], vertical_alignment="center")
            if key == "custom":
                with pic:
                    ui.icon_thumb("tune")
            else:
                ex = find_exercise(cover[key])
                thumb = mini_url(ex) if ex else None
                if thumb:
                    with pic:
                        ui.thumb(thumb, "sm")
            text.markdown(f"**{label}**" + ("  :violet-badge[Suggested]" if key == suggested else ""))
            text.caption(desc)
            if act.button("Choose", key=f"day_{key}", width="stretch"):
                st.session_state.update(t_phase="lineup", t_day=key)
                ui.to_workout(pages)


def _week_section(username):
    """Your week, at the top of Workout: what's planned, or one tap to plan it."""
    plan = week_plan.get(username)
    st.subheader("Your week", anchor=False)
    if plan:
        st.html(week_plan.week_html(username, plan, training.week_dots(session_data.all_sets(username))))
        st.button("Edit my week", icon=":material/edit_calendar:", key="wk_plan_edit", on_click=_open_plan, args=(True,))
    else:
        st.caption("Pick your training days once. Then Home shows today's workout, ready to start.")
        st.button("Plan my week", icon=":material/calendar_month:", key="wk_plan_new", on_click=_open_plan)
    st.write("")


def _open_plan(edit=False):
    for k in [k for k in st.session_state if k.startswith("wp_")]:
        del st.session_state[k]  # a fresh draft from what's saved
    if edit:  # straight to the week you already have, day by day from Monday
        st.session_state.update(wp_step=3, wp_day=0, wp_edit=True)
    _go("plan")


PLAN_STEPS = ["How many days", "Which days", "Your goal", "Day by day", "Walking", "Your week"]


def _plan_nav(step):
    """Back always works: one day back, one step back, or out of the planner from the first screen."""
    if st.button("Back", icon=":material/arrow_back:", key="wp_back"):
        day = int(st.session_state.get("wp_day", 0))
        if step == 3 and day > 0:
            st.session_state["wp_day"] = day - 1
        elif step == 3 and not st.session_state.get("wp_edit"):
            st.session_state["wp_step"] = 2
        elif step in (0, 3):
            _go("day")
        elif step == 4:
            st.session_state.update(wp_step=3, wp_day=6)
        else:
            st.session_state["wp_step"] = step - 1
        st.rerun()


def _draft(username):
    """The week being edited: a copy of what is saved (or kept while you edit a playlist)."""
    if "wp_sess" not in st.session_state:
        st.session_state["wp_sess"] = {d: [dict(x, items=list(x["items"])) for x in v]
                                       for d, v in week_plan.all_sessions(username).items()}
    return st.session_state["wp_sess"]


def plan_view(username, pages):
    """Plan my week as four short steps: how many days, which days, your goal, then the week to review."""
    step = int(st.session_state.get("wp_step", 0))
    settings = session_data.settings(username)
    _plan_nav(step)
    day = int(st.session_state.get("wp_day", 0))
    left = (f"{week_plan.DAYS[day]} · day {day + 1} of 7" if step == 3 else f"Step {step + 1} of {len(PLAN_STEPS)}")
    st.html('<div class="bs-seg">' + "".join(
        f'<i class="{"done" if i < step else "now" if i == step else ""}"></i>' for i in range(len(PLAN_STEPS)))
        + f'</div><p style="opacity:.7;margin:0 0 .3rem;font-size:.9rem">{left}</p>')
    st.html(SESSION_CSS)

    if step == 0:
        st.title("How many days a week do you want to train?")
        st.caption("Count walks and skill practice too. Start with what fits your life; you can change it any week.")
        if "wp_n" not in st.session_state:  # widget values vanish when their step is off screen: keep a copy (_v)
            st.session_state["wp_n"] = st.session_state.get("wp_n_v") or len(week_plan.default_days(username))
        n = st.pills("Days a week", list(range(1, 8)), key="wp_n", label_visibility="collapsed")
        st.caption({None: "Pick a number to continue.", 1: "A good start. One session a week still builds strength.",
                    2: "Enough for real progress.", 3: "A classic beginner week, with a day off between.",
                    4: "Room to train upper and lower body twice.", 5: "A busy week. Keep at least one or two easy days.",
                    6: "Lots of training. Make rest days count.", 7: "Every day. Mix in walks and easy days."}[n])
        with st.container(key="bs-donebar"):
            if st.button("Continue", type="primary", key="wp_next0", width="stretch", disabled=not n):
                if n != st.session_state.get("wp_n_v"):
                    st.session_state["wp_days_v"] = [week_plan.DAYS[d][:3] for d in week_plan.default_days(username, n)]
                st.session_state["wp_n_v"] = n
                st.session_state["wp_step"] = 1
                st.rerun()

    elif step == 1:
        n = int(st.session_state.get("wp_n_v") or 3)
        if "wp_days" not in st.session_state:
            st.session_state["wp_days"] = st.session_state.get("wp_days_v") or [
                week_plan.DAYS[d][:3] for d in week_plan.default_days(username, n)]
        st.title("Which days?")
        st.caption(f"Pick {n}. We spread them out so your muscles get a day between.")
        short = [d[:3] for d in week_plan.DAYS]
        picked = st.pills("Days", short, selection_mode="multi", key="wp_days", label_visibility="collapsed") or []
        if len(picked) != n:
            st.caption(f"{len(picked)} of {n} picked." + (" That's fine too: we'll plan the days you picked."
                                                          if picked else ""))
        with st.container(key="bs-donebar"):
            if st.button("Continue", type="primary", key="wp_next1", width="stretch", disabled=not picked):
                st.session_state["wp_days_v"] = picked
                st.session_state["wp_step"] = 2
                st.rerun()

    elif step == 2:
        st.title("What are your goals this week?")
        st.caption("Pick as many as you like. The first one you pick decides your main days; the others add light "
                   "extras like a walk or a stretch on free days.")
        if "wp_goals" not in st.session_state:
            st.session_state["wp_goals"] = st.session_state.get("wp_goals_v") or week_plan.default_goals(username)
        gids = list(week_plan.GOALS)
        goals = st.pills("Goals", gids, selection_mode="multi", key="wp_goals", label_visibility="collapsed",
                         format_func=lambda g: week_plan.GOALS[g][0]) or []
        for g in goals:
            st.caption(f"**{week_plan.GOALS[g][0]}:** {week_plan.GOALS[g][1]}")
        st.markdown("##### How do you split your training?")
        if "wp_split" not in st.session_state:
            st.session_state["wp_split"] = st.session_state.get("wp_split_v") or "full"
        split = st.pills("Split", list(week_plan.SPLITS), key="wp_split", label_visibility="collapsed",
                         format_func=lambda k: week_plan.SPLITS[k][0]) or "full"
        st.caption(week_plan.SPLITS[split][1] + " You can change any day, and mix in skills, walks and warm-ups.")
        with st.container(key="bs-donebar"):
            if st.button("See my week", type="primary", key="wp_next2", width="stretch", disabled=not goals):
                days = [[d[:3] for d in week_plan.DAYS].index(x) for x in st.session_state.get("wp_days_v") or []]
                st.session_state["wp_goals_v"] = list(goals)
                st.session_state["wp_split_v"] = split
                draft = week_plan.suggest(username, days, list(goals), split)
                st.session_state["wp_sess"] = {int(d): week_plan.legacy_sessions(k) for d, k in draft.items()}
                st.session_state.update(wp_step=3, wp_day=0)
                st.rerun()

    elif step == 3:  # one day at a time: its skills, workouts and interval walks, shown and editable
        by_day = _draft(username)
        _week_strip(username, by_day, current=day)
        st.title(week_plan.DAYS[day], anchor=False)
        _day_editor(username, pages, day, by_day)
        with st.container(key="bs-donebar"):
            nxt = week_plan.DAYS[day + 1] if day < 6 else "Walking"
            if st.button(f"Next: {nxt}", type="primary", icon=":material/arrow_forward:", key="wp_next3", width="stretch"):
                if day < 6:
                    st.session_state["wp_day"] = day + 1
                else:
                    st.session_state["wp_step"] = 4
                st.rerun()

    elif step == 4:  # an overall walking goal, on top of whatever each day holds
        by_day = _draft(username)
        st.title("Walking")
        mins = week_plan.session_walk_minutes(by_day)
        st.caption("Do you want a daily step goal on top of your plan? It goes on any day, next to a workout or a rest day, "
                   "and Home shows it to tick off." + (f" Your week already has about {mins} minutes of planned walking." if mins else ""))
        habit = week_plan.walk_habit(username) or {}
        if "wp_walk_steps" not in st.session_state:
            back = st.session_state.get("wp_walk_v") or {}
            steps0 = back.get("steps", habit.get("steps"))
            st.session_state["wp_walk_steps"] = f"{steps0:,}" if steps0 else "Off"
            st.session_state["wp_walk_days"] = back.get("days", habit.get("days", [0, 2, 4, 5]))
        st.select_slider("Steps a day", week_plan.STEP_CHOICES, key="wp_walk_steps")
        if st.session_state["wp_walk_steps"] != "Off":
            st.pills("On these days", list(range(7)), selection_mode="multi", key="wp_walk_days",
                     format_func=lambda d: week_plan.DAYS[d][:3])
            st.caption(research.do("steps-mortality") or "")
        else:
            st.caption("Off is fine. You can add a step goal any time.")
        with st.container(key="bs-donebar"):
            if st.button("See my week", type="primary", icon=":material/arrow_forward:", key="wp_next4", width="stretch"):
                st.session_state["wp_step"] = 5
                st.rerun()

    else:  # the whole week, then save
        goals = st.session_state.get("wp_goals_v") or week_plan.default_goals(username)
        by_day = _draft(username)
        st.title("Here's your week")
        st.caption("Tap a day to change it.")
        valid_keys = {k for k, _ in week_plan.options(username)}
        cleaned = {d: week_plan.clean_sessions(v, valid_keys) for d, v in by_day.items() if week_plan.clean_sessions(v, valid_keys)}
        for d in range(7):
            found = cleaned.get(d)
            if found:
                first = found[0]["items"][0]
                opened, _ = ui.tap_row(f"wpr{d}", week_plan.mini(username, first), week_plan.sessions_title(username, found, short=True),
                                       "", kicker=week_plan.DAYS[d])
            else:
                opened, _ = ui.tap_row(f"wpr{d}", "bedtime", "Rest day", "", kicker=week_plan.DAYS[d], icon=True)
            if opened:
                st.session_state.update(wp_step=3, wp_day=d)
                st.rerun()
        steps = st.session_state.get("wp_walk_steps", "Off")
        if steps != "Off":
            wd = ", ".join(week_plan.DAYS[d][:3] for d in sorted(st.session_state.get("wp_walk_days") or []))
            st.caption(f"Walking goal: {steps} steps on {wd or 'no days yet'}.")
        mins = week_plan.session_walk_minutes(by_day)
        if mins:
            st.caption(f"This week has about {mins} walking minutes. The guideline is 150 to 300; over 250 is where "
                       "studies saw clear weight loss.")
        st.markdown("##### How to use this plan")
        for g in goals:
            for rid in week_plan.GOALS[g][2]:
                line = research.do(rid)
                if line:
                    st.caption(line)
        chosen = {str(d): v[0]["items"][0] for d, v in cleaned.items()}
        n = len(chosen)
        unchanged = cleaned == week_plan.all_sessions(username)
        just_saved = st.session_state.get("wp_saved", False) and unchanged
        if st.session_state.pop("wp_popup", False):
            _week_dialog(username, pages, chosen, n)
        with st.container(key="bs-donebar"):
            if just_saved:
                if st.button("Go to Home", type="primary", icon=":material/home:", key="wp_home", width="stretch"):
                    st.session_state.pop("wp_saved", None)
                    st.switch_page(pages["home"])
            elif st.button("Save my week", type="primary", icon=":material/check:", key="wp_save", width="stretch"):
                week_plan.save_sessions(username, by_day)
                session_data.save_settings(username, walk_habit=(
                    {"steps": int(steps.replace(",", "")), "days": sorted(st.session_state.get("wp_walk_days") or [])}
                    if steps != "Off" else None))
                st.session_state.pop("wp_walk_v", None)
                session_data.save_settings(username, plan_goal=list(goals), weekly_goal=max(1, n))
                st.session_state["wp_saved"] = True
                st.session_state["wp_popup"] = True
                st.rerun()


@st.dialog(" ")
def _week_dialog(username, pages, chosen, n):
    """The moment the week is saved: its days' pictures stack in, a tick, then where to go next."""
    imgs = [week_plan.mini(username, v) for v in chosen.values() if v != week_plan.REST]
    ui.created("Your week is planned", f"{n} day{'s' if n != 1 else ''} this week", imgs)
    st.caption("Home shows today's workout, ready to start. You can change any day later from Home.")
    if st.button("Go to Home", type="primary", icon=":material/home:", key="wpd_home", width="stretch"):
        st.session_state.pop("wp_saved", None)
        ui.go("home")
    if st.button("Keep editing", key="wpd_stay", width="stretch"):
        st.rerun()


def _picked_day():
    """The weekday open in the planner: what was tapped last, else today."""
    from datetime import date

    d = st.session_state.get("wp_pick")
    if d is None:
        d = st.session_state.get("wp_sel", date.today().weekday())
    st.session_state["wp_sel"] = d
    return d


def _week_strip(username, by_day, current=None):
    """The week at a glance: seven day cards with the first item's picture (and a + when there is more), then tap a day."""
    import html as _h
    from datetime import date

    today_i = date.today().weekday()
    valid = {k for k, _ in week_plan.options(username)}
    cards = []
    for d in range(7):
        found = week_plan.clean_sessions(by_day.get(d), valid)
        first = found[0]["items"][0] if found else None
        n_items = sum(len(x["items"]) for x in found)
        pic = week_plan.mini(username, first) if first else None
        text = week_plan.sessions_title(username, found, short=True) if found else "Rest"
        img = f'<img src="{_h.escape(pic)}" alt="">' if pic else '<span class="z ms">bedtime</span>'
        cards.append(f'<div class="c{" t" if d == today_i else ""}{" r" if not first else ""}{" on" if d == current else ""}">'
                     f'<b>{week_plan.DAYS[d][:3]}{" +" if n_items > 1 else ""}</b>{img}<i>{_h.escape(text)}</i></div>')
    st.html("<style>.bs-ws{display:grid;grid-template-columns:repeat(7,1fr);gap:.3rem;margin:.2rem 0 .6rem}"
            ".bs-ws .c{text-align:center;font-size:.7rem;border-radius:12px;padding:.35rem .1rem;background:rgba(139,92,246,.1);"
            "min-width:0}.bs-ws .c.r{opacity:.55}.bs-ws .c.on{outline:2px solid var(--bs-accent-ink);opacity:1}.bs-ws .c.t b{color:var(--bs-accent-ink)}"
            ".bs-ws img,.bs-ws .z{display:block;width:100%;aspect-ratio:1;object-fit:cover;border-radius:8px;margin:.25rem 0;"
            "background:rgba(139,92,246,.12)}.bs-ws .z{text-align:center;line-height:2.4}.bs-ws .ms{font-family:'Material Symbols Rounded';font-size:1.6rem;opacity:.7;color:var(--bs-accent-ink)}"
            ".bs-ws i{display:block;font-style:normal;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;padding:0 .1rem}</style>"
            f'<div class="bs-ws">{"".join(cards)}</div>')


def _set_item(d, si, ii):
    """A day's item box changed: copy it into the kept draft."""
    by_day = st.session_state["wp_sess"]
    v = st.session_state.get(f"wps_item_{d}_{si}_{ii}")
    if v and si < len(by_day.get(d, [])) and ii < len(by_day[d][si]["items"]):
        by_day[d][si]["items"][ii] = v


def _set_when(d, si):
    by_day = st.session_state["wp_sess"]
    if si < len(by_day.get(d, [])):
        by_day[d][si]["when"] = st.session_state.get(f"wps_when_{d}_{si}") or "Anytime"


def _add_item(d, si):
    by_day = st.session_state["wp_sess"]
    v = st.session_state.get(f"wps_add_{d}_{si}")
    st.session_state[f"wps_add_{d}_{si}"] = None
    if v and si < len(by_day.get(d, [])) and len(by_day[d][si]["items"]) < week_plan.MAX_ITEMS:
        by_day[d][si]["items"].append(v)


def _drop_item(d, si, ii):
    by_day = st.session_state["wp_sess"]
    items = by_day[d][si]["items"]
    if ii < len(items):
        del items[ii]
    if not items:  # an empty session is nothing: take it away
        del by_day[d][si]


def _reorder(username, d, si):
    by_day = st.session_state["wp_sess"]
    if si < len(by_day.get(d, [])):
        by_day[d][si]["items"] = week_plan.usual_order(username, by_day[d][si]["items"])


KIND_CSS = """<style>
.wp-rest{display:grid;justify-items:center;gap:.25rem;text-align:center;padding:1.2rem .5rem;border-radius:18px;
  background:rgba(139,92,246,.08);margin:.2rem 0 .7rem}
.wp-rest span{font-family:'Material Symbols Rounded';font-size:2.6rem;color:var(--bs-accent-ink)}.wp-rest i{opacity:.7;font-style:normal;font-size:.9rem}
.wp-sum{display:flex;flex-wrap:wrap;gap:.35rem;align-items:center;margin:0 0 .6rem}
.wp-chip,.wp-kind{font-size:.72rem;font-weight:650;border-radius:999px;padding:.12rem .6rem;display:inline-block;color:#fff;letter-spacing:.02em}
.k-strength{--kc:#DB2777}.k-skill{--kc:#7C3AED}.k-cardio{--kc:#0D9488}.k-warmup{--kc:#D97706}.k-cooldown{--kc:#2563EB}
.wp-chip,.wp-kind{background:var(--kc)}
[class*="st-key-wpk-"]{border-left:4px solid var(--kc);padding-left:.7rem;margin:.5rem 0;border-radius:4px}
[class*="st-key-wpk-strength"]{--kc:#DB2777}[class*="st-key-wpk-skill"]{--kc:#7C3AED}[class*="st-key-wpk-cardio"]{--kc:#0D9488}
[class*="st-key-wpk-warmup"]{--kc:#D97706}[class*="st-key-wpk-cooldown"]{--kc:#2563EB}
</style>"""


def _add_session(d):
    by_day = st.session_state["wp_sess"]
    if len(by_day.setdefault(d, [])) < week_plan.MAX_SESSIONS:
        taken = {s["when"] for s in by_day[d]}
        by_day[d].append({"when": next((w for w in week_plan.WHENS if w not in taken), "Anytime"), "items": []})


def _day_editor(username, pages, d, by_day):
    """One day, in sessions: each session has a time of day and any number of items (a workout, a skill, an interval
    walk...). 'Lower body + a 30-minute incline walk in the afternoon' is one session with two items."""
    name = week_plan.DAYS[d]
    opts = [(k, v) for k, v in week_plan.options(username) if k != week_plan.REST]
    add_keys, add_labels = week_plan.add_options(username, opts)
    labels = {**dict(opts), **add_labels}
    day = by_day.setdefault(d, [])
    st.html(KIND_CSS)
    if not day:
        st.html('<div class="wp-rest"><span>bedtime</span><b>Rest day</b><i>Rest is part of the plan. Or add a workout, a skill '
                'practice, a walk or a warm-up.</i></div>')
    else:
        n_parts = sum(len(x["items"]) for x in day)
        if n_parts > 1:  # several things in one day: say so, in one line, with each part's colour
            kinds = [week_plan.item_kind(username, k) for x in day for k in x["items"]]
            chips = "".join(f'<span class="wp-chip k-{k}">{week_plan.KIND_NAMES[k]}</span>' for k in kinds)
            st.html(f'<div class="wp-sum"><b>{n_parts} parts today</b>{chips}</div>')
    for si, sess in enumerate(day):
        with st.container(border=True, key=f"wps_box_{d}_{si}"):
            hold = st.container(key=f"keep-wps-top-{d}-{si}")
            top, gone = hold.columns([3, 1], vertical_alignment="center")
            st.session_state[f"wps_when_{d}_{si}"] = sess["when"]
            top.segmented_control("When", week_plan.WHENS, key=f"wps_when_{d}_{si}", label_visibility="collapsed",
                                  on_change=_set_when, args=(d, si))
            if gone.button("Remove", key=f"wps_rm_{d}_{si}", type="tertiary", icon=":material/delete:"):
                del day[si]
                st.rerun()
            for ii, key in enumerate(sess["items"]):
                kind = week_plan.item_kind(username, key)
                part = st.container(key=f"wpk-{kind}-{d}-{si}-{ii}")   # a coloured block per part, so three parts read as three parts
                st.session_state[f"wps_item_{d}_{si}_{ii}"] = key if key in labels else None
                part.html(f'<div class="wp-kind k-{kind}">{week_plan.KIND_NAMES[kind]}</div>')
                c1, c2 = part.container(key=f"keep-wps-row-{d}-{si}-{ii}").columns([5, 1], vertical_alignment="center")
                c1.selectbox("Item", add_keys, format_func=lambda o: labels.get(o, o), key=f"wps_item_{d}_{si}_{ii}",
                             label_visibility="collapsed", on_change=_set_item, args=(d, si, ii))
                c2.button("", key=f"wps_x_{d}_{si}_{ii}", icon=":material/close:", type="tertiary", help="Take this out",
                          on_click=_drop_item, args=(d, si, ii))
                got = week_plan.contents(username, key)
                if got:  # see the moves, change them, keep it as your own version of this workout
                    names, _, _ = got
                    q1, q2 = part.columns([3, 1.4], vertical_alignment="center")
                    q1.caption(", ".join(n.replace("Skill: ", "") for n in names[:4]) + ("..." if len(names) > 4 else ""))
                    if q2.button("See and edit", key=f"wps_edit_{d}_{si}_{ii}", width="stretch"):
                        _edit_day(username, pages, d, key, (si, ii))
                    with part.expander("See the moves"):
                        _moves_view(names, got[1])
                elif key.startswith("iv:"):
                    info = week_plan.describe(username, key)
                    if info:
                        part.caption(info[2])
            if len(sess["items"]) < week_plan.MAX_ITEMS:
                if len(sess["items"]) > 1 and week_plan.usual_order(username, sess["items"]) != sess["items"]:
                    st.button("Put in the usual order", key=f"wps_ord_{d}_{si}", icon=":material/swap_vert:", type="tertiary",
                              help="Warm-up, skill, strength, then cardio, then cool-down: skills and heavy work while you are fresh",
                              on_click=_reorder, args=(username, d, si))
                st.selectbox("Add", add_keys, format_func=lambda o: add_labels.get(o, o),
                             key=f"wps_add_{d}_{si}", index=None, label_visibility="collapsed", on_change=_add_item, args=(d, si),
                             placeholder="Add a workout, skill, walk or warm-up..." if not sess["items"] else
                             "Add another to this session (a warm-up, a walk, a skill...)")
    if len(day) < week_plan.MAX_SESSIONS:
        st.button("Add a session" if day else "Plan this day", key=f"wps_new_{d}", icon=":material/add:", on_click=_add_session,
                  args=(d,), width="stretch", type="secondary")


def _moves_view(names, tpl):
    """The moves of a planned workout with their pictures, sets and reps (the same list as the workout's own page)."""
    rows = []
    for n in names:
        if n.startswith("Skill: "):
            continue
        ex = find_exercise(n)
        t = tpl.get(n) or {}
        amount = (f"{t.get('sets', 3)} \u00d7 {t.get('rep_low', 10)}" + ("-" + str(t["rep_high"]) if t.get("rep_high") and t.get("rep_high") != t.get("rep_low") else "")
                  + (" s hold" if t.get("hold") else " reps")) if t else ""
        img = f'<img src="{html.escape(mini_url(ex))}" alt="">' if ex else "<span></span>"
        rows.append(f'<div class="mv">{img}<div><b>{html.escape(n)}</b><br><small>{amount}</small></div></div>')
    st.html("<style>.mv{display:flex;gap:.7rem;align-items:center;padding:.35rem 0;border-bottom:1px solid rgba(139,92,246,.14)}"
            ".mv img,.mv span{width:52px;height:52px;border-radius:10px;object-fit:cover;flex:none;background:rgba(139,92,246,.12)}"
            ".mv small{opacity:.7}</style>" + "".join(rows))


def _edit_day(username, pages, day, key, at=(0, 0)):
    """Open this day's workout in the playlist editor (same screen as New playlist). Saving makes it your own
    playlist, puts it on this day, and comes back to the planner."""
    import playlist_builder

    # the unsaved week (wp_sess) stays in the session; remember which item is being edited, to put the new playlist there
    st.session_state["wp_editing"] = (day, at[0], at[1])
    steps = st.session_state.get("wp_walk_steps", "Off")
    st.session_state["wp_walk_v"] = {"steps": int(steps.replace(",", "")) if steps != "Off" else None,
                                     "days": st.session_state.get("wp_walk_days") or []}
    names, tpl, title = week_plan.contents(username, key)
    playlist_builder.start(username, picked=[n for n in names if not n.startswith("Skill: ")],
                           name=f"{title} ({week_plan.DAYS[day][:3]})",
                           amounts={n: [int(t.get("sets") or 3), int(t.get("rep_low") or 10)] for n, t in tpl.items()},
                           back_to_plan=day)
    st.switch_page(pages["lifts"])


BARS_CSS = """<style>
.bs-next{text-align:center;margin:.1rem 0 .6rem;font-size:.95rem}.bs-next b{color:var(--c)}
.bs-rounds{display:flex;flex-wrap:wrap;gap:.35rem;justify-content:center;margin:.3rem 0 .8rem}
.bs-rounds i{font-style:normal;font-size:.78rem;font-weight:650;padding:.25rem .6rem;border-radius:999px;background:rgba(139,92,246,.12)}
.bs-rounds i.easy{background:rgba(13,148,136,.14)}.bs-rounds i.hard{background:rgba(219,39,119,.14)}
.bs-rounds i.done{opacity:.5;text-decoration:line-through}.bs-rounds i.now{background:var(--c);color:#fff;opacity:1;text-decoration:none}
</style>"""


def _tones_js(tones):
    """Short tones made in the browser (no sound file). tones = [(hertz, seconds_long, seconds_from_now)], plus a buzz on phones."""
    calls = ",".join(f"[{hz},{ln},{at}]" for hz, ln, at in tones)
    return ("<script>(() => { try { const A = window.AudioContext || window.webkitAudioContext; const c = new A();"
            f" [{calls}].forEach(([hz, ln, at]) => {{ const t = c.currentTime + at; const o = c.createOscillator(), g = c.createGain();"
            ' o.type = "square"; o.frequency.value = hz; g.gain.setValueAtTime(0.0001, t);'
            " g.gain.exponentialRampToValueAtTime(0.13, t + .01); g.gain.exponentialRampToValueAtTime(0.0001, t + ln);"
            " o.connect(g).connect(c.destination); o.start(t); o.stop(t + ln + .02); });"
            " navigator.vibrate && navigator.vibrate(40); } catch (e) {} })();</script>")


def _count_js(left):
    """'dun, dun, diin': a low beep for each of the last seconds, the last one a little higher. Scheduled all at once,
    so a page tick that arrives late can never make a beep go missing."""
    return _tones_js([(659 if k == 1 else 523, .16, left - k) for k in cardio.countdown_beeps(left)])


CHANGE_BEEP = _tones_js([(1047, .5, 0), (1309, .5, .12)])  # the "diin" when the next part starts
AWAKE_JS = """<script>try { navigator.wakeLock && navigator.wakeLock.request("screen"); } catch (e) {}</script>"""
KIND_COLOR = {cardio.EASY: "#0D9488", cardio.HARD: "#DB2777", cardio.WARM: "#7C3AED", cardio.COOL: "#7C3AED"}


def _elapsed(run):
    return run["acc"] + (time.time() - run["t0"] if run["t0"] else 0)


@st.fragment(run_every=1)
def _walk_clock(sound=True):
    """The ring. Steady walks count up. Interval plans count each part down, say what comes next (and its pace), beep for
    the last three seconds, 'diin' at each change, and show every part with the current one lit."""
    run = st.session_state.get("t_walk_run") or {}
    if not run:
        return
    secs = int(_elapsed(run))
    plan, unit = run.get("plan"), run.get("unit", "")
    if not plan:  # steady walk: a clock counting up
        ui.ring("#7C3AED", min(100, secs % 3600 / 36), "Walking" if run["t0"] else "Paused" if secs else "Ready",
                cardio.clock(secs), [run.get("steady")])
        return
    i, left, finished = cardio.where(plan, secs)
    seg = plan[i]
    color = KIND_COLOR.get(seg.kind, "#7C3AED")
    if run["t0"]:
        if run.get("seen") is not None and run["seen"] != i and sound:
            st.html(CHANGE_BEEP, unsafe_allow_javascript=True, width=1)  # the "diin": the next part has begun
        run["seen"] = i
        if left <= 3 and not finished and run.get("beeped") != i and sound:
            run["beeped"] = i
            st.html(_count_js(left), unsafe_allow_javascript=True, width=1)
    if finished and run["t0"]:  # all done: stop the clock so the minutes stay the plan's length
        run["acc"], run["t0"] = float(cardio.total(plan)), None
        ui.ping()
        st.rerun(scope="app")
    n_parts = len(cardio.work_parts(plan))
    state = ("Nicely done." if finished else f"Part {seg.part} of {n_parts}" if seg.part
             else "Easing in" if seg.kind == cardio.WARM else "Easing out")
    pace = cardio.pace(seg, unit)
    ui.ring(color, 100 * (1 - left / seg.secs) if seg.secs else 100, "Done" if finished else seg.name, cardio.clock(left),
            [state, "" if finished else pace])
    nxt = cardio.upcoming(plan, i)
    if nxt and not finished:
        npace = cardio.pace(nxt, unit)
        st.html(BARS_CSS + f"<div class='bs-next' style='--c:{KIND_COLOR.get(nxt.kind, '#7C3AED')}'>Next: <b>{html.escape(nxt.name)}</b> "
                f"for {cardio.clock(nxt.secs)}" + (f", {html.escape(npace)}" if npace else "") + "</div>")
    done = cardio.parts_done(plan, secs)
    chips = "".join(f"<i class='{s.kind} {'done' if s.part <= done else 'now' if s is seg and not finished else ''}'>"
                    f"{html.escape(s.name)} {cardio.clock(s.secs)}</i>" for s in cardio.work_parts(plan))
    st.html(BARS_CSS + f"<div class='bs-rounds' style='--c:{color}'>{chips}</div>")


ROW_COLS = {"name": "What", "kind": "Easy or hard", "time": "How long", "speed": "Speed", "incline": "Incline %", "times": "Times"}


def _rows_table(rows, key, unit):
    """The plan as a table you can type into: one row per part, add or delete rows. Returns clean rows (dicts)."""
    import pandas as pd

    df = pd.DataFrame(rows or [], columns=list(ROW_COLS)).rename(columns=ROW_COLS)
    df["Easy or hard"] = df["Easy or hard"].fillna("easy").astype(str).str.lower().map({"hard": "Hard"}).fillna("Easy")
    df["How long"] = df["How long"].astype(str)
    cfg = {"What": st.column_config.TextColumn("What", help="Walk, Run, Rest... any name", max_chars=24),
           "Easy or hard": st.column_config.SelectboxColumn("Easy or hard", options=["Easy", "Hard"]),
           "How long": st.column_config.TextColumn("How long", help="5 = 5 minutes, 2:30, or 20s"),
           "Speed": st.column_config.NumberColumn(f"Speed ({unit})", min_value=0, max_value=30, step=0.1, format="%.1f"),
           "Incline %": st.column_config.NumberColumn("Incline %", min_value=0, max_value=40, step=0.5, format="%.1f"),
           "Times": st.column_config.NumberColumn("Times", min_value=1, max_value=cardio.MAX_TIMES, step=1, format="%d",
                                                  help="Repeat this part")}
    out = st.data_editor(df, key=key, num_rows="dynamic", hide_index=True, column_config=cfg, width="stretch")
    inv = {v: k for k, v in ROW_COLS.items()}
    res = []
    for r in out.rename(columns=inv).to_dict("records"):
        r = {k: (None if v != v else v) for k, v in r.items()}  # NaN -> None
        r["kind"] = (r.get("kind") or "Easy").lower()
        res.append(r)
    return res


def _plan_summary(plan, target):
    planned, left = cardio.left_to_fill(target, plan)
    txt = f"{len(cardio.work_parts(plan))} parts, {cardio.short(cardio.total(plan))} in all."
    if left is not None:
        txt += f" {abs(left):g} min {'left to fill' if left >= 0 else 'over your target'} of {target:g}."
    return txt


def _edit_ahead(run, unit):
    """While walking: change the parts still to come (shorter runs when you get tired). The part you are in stays as it is."""
    plan = run["plan"]
    i, _, finished = cardio.where(plan, _elapsed(run))
    if finished:
        return
    tail = [s for s in plan[i + 1:] if s.part]
    if not tail:
        return
    with st.expander("Change what's coming"):
        rows = [{"name": s.name, "kind": s.kind, "time": cardio.clock(s.secs), "speed": s.speed, "incline": s.incline, "times": 1}
                for s in tail]
        ver = run.setdefault("edit_ver", 0)
        new = _rows_table(rows, f"cw_ahead_{i}_{ver}", unit)
        if st.button("Use these", key="cw_ahead_go", width="stretch"):
            cool = [s for s in plan[i + 1:] if s.kind == cardio.COOL]
            fresh = [s for s in cardio.rows_to_plan(new, 0, 0)]
            base = max([s.part for s in plan[:i + 1]] + [0])
            fresh = [s._replace(part=base + n) for n, s in enumerate(fresh, 1)]
            run["plan"] = plan[:i + 1] + fresh + cool
            run["edit_ver"] = ver + 1
            st.rerun()


def walk_view(username, pages):
    """A walk or a run, two ways. Steady: a clock counting up. Intervals: build your own plan part by part (walk 5, run 2,
    ...), with the speed and incline for each, a target length, saved plans, and changes while you go. The ring shows the
    current part; a beep counts the last three seconds and 'diin' marks the change. Minutes are logged at the end."""
    import plan as wp

    st.session_state["_focus_mode"] = True
    settings = session_data.settings(username)
    kind = st.session_state.get("t_walk", "brisk")
    title, meta, steps = wp.WALKS.get(kind, wp.WALKS["brisk"])
    if st.button("Back", icon=":material/arrow_back:", key="walk_back"):
        st.session_state.pop("t_walk_run", None)
        st.switch_page(pages["home"])
    st.title(title)
    st.caption(meta)
    run = st.session_state.setdefault("t_walk_run", {"acc": 0.0, "t0": None})
    started = bool(run["t0"] or run["acc"])
    last = settings.get("cardio_last") or {}
    saved = cardio.clean_saved(settings.get("cardio_plans"))
    unit = "mph" if session_data.unit(username) != "kg" else "km/h"
    mode = st.segmented_control("How", ["Steady", "Intervals"], default="Intervals" if kind == "intervals" else "Steady",
                                key="walk_mode", label_visibility="collapsed", disabled=started) or "Steady"
    intervals = mode == "Intervals"

    # what the plan starts from: your last one, a ready-made one, or one you saved (picking one replaces the table)
    if "cw_rows" not in st.session_state:
        first = cardio.PRESETS["walkrun"][1]
        st.session_state.update(cw_rows=last.get("rows") or first["rows"], cw_warm=int(last.get("warm", first["warm"])),
                                cw_cool=int(last.get("cool", first["cool"])), cw_target=float(last.get("target", 0)), cw_ver=0)
        st.session_state["cw_src"] = [dict(r) for r in st.session_state["cw_rows"]]
    if intervals and not started:
        names = {**{f"p:{k}": v[0] for k, v in cardio.PRESETS.items()}, **{f"s:{n}": n for n in saved}}
        pick = st.pills("Start from", list(names), format_func=lambda k: names[k], key="walk_preset")
        if pick and pick != st.session_state.get("cw_picked"):
            src = cardio.PRESETS[pick[2:]][1] if pick.startswith("p:") else saved.get(pick[2:])
            if src:
                st.session_state.update(cw_rows=[dict(r) for r in src["rows"]], cw_warm=int(src["warm"]),
                                        cw_cool=int(src["cool"]), cw_picked=pick, cw_ver=st.session_state["cw_ver"] + 1)
                st.session_state["cw_src"] = [dict(r) for r in src["rows"]]
        elif not pick:
            st.session_state["cw_picked"] = None

    top = st.container()  # the ring and Start sit first on the page, but are filled in last
    steady = ""
    if intervals and not started:
        with st.expander("Build your plan", expanded=bool(st.session_state.get("cw_open"))):
            st.caption("One row for each part, like you'd say it: Walk 5 min, Run 2 min, Walk 2 min. Change any row, add rows, "
                       "or repeat one with Times.")
            # the table always starts from the same rows for one version (a preset, a fill); only its RESULT is stored.
            # Feeding the result back in as the starting rows makes the table lose what you typed.
            rows = _rows_table(st.session_state["cw_src"], f"cw_tbl_{st.session_state['cw_ver']}", unit)
            st.session_state["cw_rows"] = rows
            a, b, c3 = st.columns(3)
            st.session_state["cw_warm"] = 60 * a.number_input("Warm up (min)", 0, 60, int(st.session_state["cw_warm"]) // 60)
            st.session_state["cw_cool"] = 60 * b.number_input("Cool down (min)", 0, 60, int(st.session_state["cw_cool"]) // 60)
            st.session_state["cw_target"] = c3.number_input("Target (min)", 0.0, 600.0, float(st.session_state["cw_target"]), step=5.0,
                                                           help="Optional: say 60 and it shows how much is left to fill.")
            built = cardio.rows_to_plan(rows, st.session_state["cw_warm"], st.session_state["cw_cool"])
            if built:
                st.caption(_plan_summary(built, st.session_state["cw_target"]))
                _, left = cardio.left_to_fill(st.session_state["cw_target"], built)
                if left and left > 0 and st.button(f"Add {cardio.short(int(left * 60))} of easy walking", key="cw_fill", width="stretch"):
                    easy = next((r for r in rows if r.get("kind") == "easy"), {})
                    st.session_state["cw_rows"] = rows + [{"name": easy.get("name") or "Walk", "kind": "easy",
                                                          "time": f"{int(round(left * 60))}s", "speed": easy.get("speed"),
                                                          "incline": easy.get("incline"), "times": 1}]
                    st.session_state["cw_src"] = [dict(r) for r in st.session_state["cw_rows"]]
                    st.session_state["cw_ver"] += 1
                    st.session_state["cw_open"] = True
                    st.rerun()
            n1, n2 = st.columns([3, 1.4], vertical_alignment="bottom")
            nm = n1.text_input("Save this plan as", key="cw_name", placeholder="Tuesday treadmill")
            if n2.button("Save", key="cw_save", width="stretch", disabled=not (nm.strip() and built)):
                plans = {**saved, nm.strip()[:40]: {"rows": rows, "warm": st.session_state["cw_warm"], "cool": st.session_state["cw_cool"]}}
                session_data.save_settings(username, cardio_plans=plans)
                st.session_state["cw_open"] = True
                st.toast(f"Saved: {nm.strip()[:40]}", icon=":material/check:")
                st.rerun()
            if saved:
                gone = st.selectbox("Remove a saved plan", [""] + list(saved), format_func=lambda x: x or "Choose one",
                                    key="cw_remove")
                if gone and st.button(f"Remove {gone}", key="cw_remove_go"):
                    session_data.save_settings(username, cardio_plans={n: p for n, p in saved.items() if n != gone})
                    st.session_state["cw_picked"] = None
                    st.rerun()
        plan = cardio.rows_to_plan(st.session_state["cw_rows"], st.session_state["cw_warm"], st.session_state["cw_cool"])
    elif not intervals and not started:
        with st.expander("Speed and incline"):
            e1, e2 = st.columns(2)
            sp = e1.number_input(f"Speed ({unit})", 0.0, 30.0, float(last.get("steady_speed", 3.0)), step=0.1, key="cw_ss")
            inc = e2.number_input("Incline %", 0.0, 40.0, float(last.get("steady_incline", 12.0 if kind == "incline" else 0.0)),
                                  step=0.5, key="cw_si")
        steady = ", ".join(x for x in (f"{sp:g} {unit}" if sp else "", f"{inc:g}% incline" if inc else "") if x)
        st.session_state["cw_steady"] = (sp, inc)
        plan = None
    else:
        plan = run.get("plan")
    if not started:  # until Start, the ring previews the plan as it is now
        run["plan"], run["unit"], run["steady"] = (plan or None), unit, steady
    elif intervals and run.get("plan"):
        plan = run["plan"]
    plan = run.get("plan") if started else plan

    with top:
        if plan and not started:
            st.caption(_plan_summary(plan, st.session_state.get("cw_target", 0)) + " A beep counts the last 3 seconds of each part.")
        elif intervals and not started:
            st.caption("Add at least one part below to build a plan.")
        _walk_clock(settings.get("sound", True))
        a, b = st.columns(2)
        finished_plan = bool(plan) and _elapsed(run) >= cardio.total(plan)
        if run["t0"]:
            if a.button("Pause", icon=":material/pause:", key="walk_pause", width="stretch"):
                run["acc"] += time.time() - run["t0"]
                run["t0"] = None
                st.rerun()
        elif finished_plan:
            a.caption("All parts done. Tap Finish to save it.")
        elif a.button("Start" if not run["acc"] else "Resume", icon=":material/play_arrow:", key="walk_go", width="stretch",
                      disabled=intervals and not plan):
            if not run["acc"]:  # first start: remember this plan for next time
                keep = dict(last)
                if intervals:
                    keep.update(rows=st.session_state["cw_rows"], warm=st.session_state["cw_warm"], cool=st.session_state["cw_cool"],
                                target=st.session_state["cw_target"])
                else:
                    keep.update(steady_speed=st.session_state["cw_steady"][0], steady_incline=st.session_state["cw_steady"][1])
                session_data.save_settings(username, cardio_last=keep)
                st.html(AWAKE_JS, unsafe_allow_javascript=True, width=1)  # keep the screen on while walking
            run["t0"] = time.time()
            st.rerun()
        elapsed_s = _elapsed(run) if started else 0
        plan_s = cardio.total(plan) if plan else 0
        default_min = max(1, round(plan_s / 60)) if plan else 30
        suggest_min, _ = cardio.finish_minutes("", default_min, elapsed_s, plan_s)
        typed = b.text_input("How long?", value=f"{suggest_min}", key=f"walk_time_{suggest_min}_{started}",
                             help="Minutes, or 60:00 or 1:00:00. Forgot to stop the timer? Type the real time.")
        mins, bad = cardio.finish_minutes(typed, default_min, elapsed_s, plan_s)
        if bad:
            st.caption("That time doesn't look right, so the suggestion is used.")
        elif cardio.forgot_clock(elapsed_s, plan_s):
            st.caption("The timer ran long, so this is the plan's length. Change it if that's wrong.")
    if started and plan and not finished_plan:
        _edit_ahead(run, unit)
    if not plan and not started and not intervals:
        ui.tracklist([(None, a_, b_) for a_, b_ in steps])
    if kind == "incline":
        e = research.get("incline-walk-12330")
        if e:
            st.caption(f"{e['claim']} ([source]({e['source']}))")
    with st.container(key="bs-donebar"):
        label = "Finish walk" if (not plan and kind in ("brisk", "incline")) else "Finish workout"
        if st.button(label, type="primary", icon=":material/flag:", key="walk_done", width="stretch"):
            first = not session_data.all_sets(username)
            session_data.log_sets(username, uuid.uuid4().hex, datetime.now().isoformat(timespec="seconds"), "cardio",
                                  [{"exercise": f"Walk: {title}", "set_no": 1, "weight": 0.0, "reps": int(mins), "is_pr": False}])
            week, _ = training.streak_summary(session_data.all_sets(username))
            walked = sum(int(x["reps"]) for x in session_data.all_sets(username) if x.get("day_type") == "cardio"
                         and training.days_since(x["performed_at"]) < 7)
            extra = [("Minutes this week", walked), ("Days this week", week)]
            if plan:
                extra.insert(0, ("Parts done", f"{cardio.parts_done(plan, _elapsed(run))} of {len(cardio.work_parts(plan))}"))
            elif run.get("steady"):
                extra.insert(0, ("Pace", run["steady"]))
            st.session_state.pop("t_walk_run", None)
            st.session_state.update(t_phase="landing", t_summary={
                "unit": session_data.unit(username), "tier": "big" if first else "none", "prs": [], "sets": 0,
                "volume": 0, "reps": 0, "minutes": int(mins), "names": [], "source": title, "first_ever": first,
                "milestones": [], "week": week, "next": "full", "day": "cardio", "extra": extra})
            st.rerun()


EXPLORE_ROWS = [  # (row title, which workouts); a workout can sit in more than one row. Rows need 3+ to show.
    ("Built for a result", lambda w, m: bool(w.get("goal"))),
    ("About an hour at the gym", lambda w, m: m >= 50),
    ("At home", lambda w, m: w.get("place") == "home" and w["focus"] not in ("stretch", "core") and not w.get("goal")),
    ("At the gym", lambda w, m: w.get("place") == "gym"),
    ("Push, pull and legs", lambda w, m: w.get("tag") in ("push", "pull", "legs")),
    ("Arms, shoulders and glutes", lambda w, m: w.get("tag") in ("arms", "shoulders", "glutes")),
    ("Full body", lambda w, m: w["focus"] == "full"),
    ("Stretch, mobility and core", lambda w, m: w["focus"] in ("stretch", "core")),
    ("20 minutes or less", lambda w, m: m <= 20),
]
MIN_ROW = 3
TINT = {"full": "124,58,237", "upper": "37,99,235", "lower": "219,39,119", "stretch": "13,148,136", "core": "234,88,12",
        "push": "37,99,235", "pull": "79,70,229", "legs": "219,39,119", "glutes": "225,29,72", "arms": "217,119,6",
        "shoulders": "8,145,178", "cardio": "220,38,38"}
TILE_CSS = """<style>
[class*="st-key-hrow-"] [data-testid="stHorizontalBlock"] { flex-wrap: nowrap !important; overflow-x: auto; gap: 12px !important;
  scroll-snap-type: x mandatory; padding: 2px 2px 10px; scrollbar-width: none; }
[class*="st-key-hrow-"] [data-testid="stHorizontalBlock"]::-webkit-scrollbar { display: none; }
[class*="st-key-hrow-"] [data-testid="stColumn"] { flex: 0 0 158px !important; width: 158px !important; min-width: 158px !important;
  position: relative; scroll-snap-align: start; }
[class*="st-key-hrow-"] [data-testid="stColumn"] [data-testid="stElementContainer"]:has(.stButton) { position: absolute; inset: 0; z-index: 2; margin: 0;
  width: 100% !important; height: 100% !important; }
[class*="st-key-hrow-"] [data-testid="stColumn"] .stButton { position: absolute; inset: 0; max-width: none !important; width: 100% !important; height: 100% !important; }
[class*="st-key-hrow-"] [data-testid="stColumn"] .stButton button { width: 100% !important; height: 100%; opacity: 0; cursor: pointer; }
[class*="st-key-hrow-"] [data-testid="stColumn"]:has(button:focus-visible) .bs-wt { outline: 3px solid #7C3AED; outline-offset: 2px; }
[class*="st-key-hrow-"] [data-testid="stColumn"]:hover .bs-wt { transform: translateY(-2px); }
.bs-wt { position: relative; width: 158px; height: 206px; border-radius: 20px; overflow: hidden; transition: transform .15s ease;
  background: var(--tint-solid); box-shadow: 0 6px 18px rgba(30,20,60,.14); }
.bs-wt img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; display: block; }
.bs-wt::after { content: ""; position: absolute; inset: 0;
  background: linear-gradient(180deg, rgba(var(--tint),.10) 0%, rgba(var(--tint),.25) 40%, rgba(16,10,34,.92) 100%); }
.bs-wt .tx { position: absolute; left: 12px; right: 12px; bottom: 12px; z-index: 1; color: #fff; }
.bs-wt .t { font-weight: 700; font-size: 1rem; line-height: 1.2; letter-spacing: -.01em; display: -webkit-box; -webkit-line-clamp: 2;
  -webkit-box-orient: vertical; overflow: hidden; }
.bs-wt .m { font-size: .76rem; opacity: .85; margin-top: .25rem; }
.bs-wt .chip { position: absolute; top: 10px; left: 10px; z-index: 1; font-size: .68rem; font-weight: 650; letter-spacing: .04em;
  color: #fff; background: rgba(var(--tint),.85); padding: .18rem .5rem; border-radius: 999px; }
.bs-rowh { font-weight: 650; font-size: 1.05rem; margin: .6rem 0 .5rem; }
.st-key-keep-wk-head [data-testid="stHorizontalBlock"] { justify-content: space-between; }
.st-key-keep-wk-head [data-testid="stColumn"]:first-child { flex: 1 1 auto !important; }
.st-key-keep-wk-head [data-testid="stColumn"]:last-child { flex: 0 0 auto !important; display: flex; justify-content: flex-end; }
.st-key-keep-wk-head button span[data-testid="stIconMaterial"] { font-size: 28px; }
</style>"""
FOCUS_CHIP = {"full": "Full body", "upper": "Upper", "lower": "Lower", "stretch": "Stretch", "core": "Core", "push": "Push",
              "pull": "Pull", "legs": "Legs", "glutes": "Glutes", "arms": "Arms", "shoulders": "Shoulders", "cardio": "Cardio"}


def cover_url(w):
    """The workout's picture: its chosen cover exercise (curated_workouts.json "cover"), else its first move."""
    ex = find_exercise(w.get("cover") or w["exercises"][0][0]) or find_exercise(w["exercises"][0][0])
    return anim_url(ex, labels=False) if ex else ""


def _open_tpl(wid):
    _go("template", t_tpl=wid)


def _tile_row(key, title, items):
    """A row of workout tiles that scrolls sideways; the whole tile is the button."""
    st.html(f'<div class="bs-rowh">{html.escape(title)}</div>')
    with st.container(key=f"hrow-{key}"):
        cols = st.columns(len(items))
        for col, (w, mins) in zip(cols, items):
            pic = cover_url(w)
            equip = "No equipment" if w["equipment"] == "None" else w["equipment"]
            kind = w["focus"] if w.get("tag") in (None, "results") else w["tag"]
            tint = TINT.get(kind, TINT["full"])
            col.html(f'<div class="bs-wt" style="--tint:{tint};--tint-solid:rgb({tint})">'
                     + (f'<img src="{html.escape(pic)}" alt="" loading="lazy">' if pic else "")
                     + f'<span class="chip">{FOCUS_CHIP.get(kind, "Workout")}</span>'
                     f'<div class="tx"><div class="t">{html.escape(w["title"])}</div>'
                     f'<div class="m">{mins} min · {html.escape(equip)}</div></div></div>')
            col.button(f"Open {w['title']}", key=f"tpl_{key}_{w['id']}", on_click=_open_tpl, args=(w["id"],))


def _curated_list():
    """Explore: search, then rows of ready-made workouts by type. Each opens a preview you can edit."""
    st.html(TILE_CSS)
    with st.container(key="keep-wk-head"):
        t, b = st.columns([5, 1], vertical_alignment="center")
        t.title("Workouts")
        if b.button("", icon=":material/close:" if st.session_state.get("wk_search_open") else ":material/search:",
                    key="wk_search_btn", help="Search workouts", type="tertiary"):
            st.session_state["wk_search_open"] = not st.session_state.get("wk_search_open")
            st.session_state.pop("wk_search", None)
            st.rerun()
    q = ""
    if st.session_state.get("wk_search_open"):
        q = st.text_input("Search", placeholder="Workout or exercise, e.g. plank, legs, stretch",
                          key="wk_search", label_visibility="collapsed").strip().lower()
    all_w = [(w, workout_minutes(w)) for w in curated()]
    if q:
        hits = [(w, m) for w, m in all_w if q in w["title"].lower() or q in w["focus"] or q in w["blurb"].lower()
                or any(q in e[0].lower() for e in w["exercises"])
                or (q in ("legs", "leg") and w["focus"] == "lower") or (q in ("arms", "chest", "back") and w["focus"] == "upper")]
        if hits:
            _tile_row("search", f"{len(hits)} workout{'s' if len(hits) != 1 else ''} for \"{q}\"", hits)
        else:
            st.caption("No workouts match. Try another word, like stretch, core or upper.")
        return
    for i, (title, test) in enumerate(EXPLORE_ROWS):
        items = [(w, m) for w, m in all_w if test(w, m)]
        if len(items) >= MIN_ROW:  # a row of one or two looks unfinished; those workouts sit in other rows
            _tile_row(f"r{i}", title, items)
    st.caption("Built on published training guidance. Open one to see why it works, and change anything.")


def _start_template(username, w):
    st.session_state["t_template"] = {e[0]: {"sets": e[1], "rep_low": e[2], "rep_high": e[3],
                                             "hold": len(e) > 4 and e[4] == "hold"} for e in w["exercises"]}
    st.session_state["t_day"] = w["focus"] if w["focus"] in ("upper", "lower", "full", "stretch", "core") else "full"
    st.session_state["t_source"] = w["title"]
    _begin(username, [e[0] for e in w["exercises"]])


def _save_template(username, w, name=None):
    name = (name or w["title"]).strip()
    have = set(session_data.routines(username))
    if name not in have:
        for ex, sets, lo, hi, *_ in w["exercises"]:
            session_data.add_routine(username, name, [ex], sets, lo, _minutes([(ex, sets)]))
    st.session_state["t_just_saved"] = name


@st.dialog("Save as a playlist")
def _save_dialog(username, w):
    """Name it first (it's how you'll find it in Library and pick it for a day)."""
    name = st.text_input("Name", value=w["title"], key="tpl_save_name", max_chars=40)
    taken = name.strip() in session_data.routines(username)
    if taken:
        st.caption("You already have a playlist with that name.")
    if st.button("Save", type="primary", icon=":material/bookmark_add:", width="stretch", key="tpl_save_ok",
                 disabled=not name.strip() or taken):
        _save_template(username, w, name)
        st.rerun()


def _tpl_back(pages):
    if st.session_state.get("t_tpl_from") == "home":  # opened from Home or the welcome screen
        if st.button("Back", icon=":material/arrow_back:", key="tpl_back_home"):
            st.session_state.pop("t_tpl_from", None)
            _go("landing")
            st.switch_page(pages["home"])
    else:
        st.button("All workouts", icon=":material/arrow_back:", on_click=_go, args=("day",), key="tpl_back")


def template_view(username, pages):
    base = next((x for x in curated() if x["id"] == st.session_state.get("t_tpl")), None)
    if not base:
        _go("day")
        st.rerun()
    w = base
    unit = session_data.unit(username)
    _tpl_back(pages)
    names = [e[0] for e in w["exercises"]]
    ui.hero(w["level"], w["title"], f"{len(names)} move{'s' if len(names) != 1 else ''}  ·  about {workout_minutes(w)} min  ·  "
            f"{w['equipment'] if w['equipment'] != 'None' else 'no equipment'}", cover_url(base) or None)
    st.write("")
    st.markdown(w["blurb"])
    if base.get("goal"):
        _goal_card(username, base, pages)
    minis = prepare_minis([e for e in (find_exercise(n) for n in names) if e])
    lifts = {l["exercise"]: l for l in session_data.lifts(username)}
    rows = []
    for name, sets, lo, hi, *kind in w["exercises"]:
        best = lifts.get(name, {}).get("pr_weight")
        amount = f"{sets} × {lo} s hold" if kind == ["hold"] else f"{sets} × {lo}-{hi} reps"
        rows.append((minis.get(name), name, amount + (f"  ·  your best {training.fmt_weight(best, unit)}" if best else ""),
                     targets.works(name)))
    ui.tracklist(rows)
    st.caption("To change it just for today, tap Start: the next page lets you edit everything before the clock "
               "starts. To keep your own version, tap Edit.")
    with st.container(key="keep-tpl-actions"):
        a, b = st.columns(2)
        if a.button("Edit", icon=":material/edit:", key="tpl_edit", width="stretch",
                    help="Opens the same editor as your playlists. Saving keeps it as your own version."):
            import playlist_builder
            playlist_builder.start(username, picked=names, name=f"{base['title']} (my version)",
                                   amounts={e[0]: [int(e[1]), int(e[2])] for e in base["exercises"]})
            st.switch_page(pages["lifts"])
        if b.button("Save as playlist", icon=":material/bookmark_add:", key="tpl_save", width="stretch"):
            _save_dialog(username, w)
    just = st.session_state.pop("t_just_saved", None)
    if just:
        ui.saved(f"Saved as {just}", "It's in Library > Playlists, ready to start or put on any day.",
                 [minis.get(n) for n in names])
    note = targets.goal_note(base)
    if note:
        _for_goal(note)
    st.markdown("##### Why it works")
    for rid in dict.fromkeys(w.get("research", []) + (note["research"] + note["expect"]["research"] if note else [])):
        e = research.get(rid)
        if e and e.get("source") and e.get("status") != "unverified":
            link = "summary" if e["status"] == "secondary" else "source"  # a summary article, not the study itself
            st.caption(f"{e['claim']} ([{link}]({e['source']}))")
    st.caption("This routine is built from that guidance. The exact routine has not itself been tested in a study.")
    st.html(SESSION_CSS)
    with st.container(key="bs-donebar"):
        if st.button("Start this workout", type="primary", icon=":material/play_arrow:", key="tpl_go", width="stretch"):
            st.session_state.pop("t_tpl_from", None)
            _start_template(username, w)
            st.rerun()


GOAL_CSS = """<style>
.bs-goal { border-radius: 16px; padding: 14px 16px; margin: 4px 0 10px; background: var(--bs-accent-soft); }
.bs-goal .k { font-size: .72rem; font-weight: 700; letter-spacing: .06em; text-transform: uppercase; color: var(--bs-accent-ink); }
.bs-goal .g { font-size: 1.05rem; font-weight: 700; margin: 2px 0 10px; }
.bs-goal ul { margin: 0; padding-left: 1.1rem; } .bs-goal li { margin: 3px 0; line-height: 1.35; }
.bs-goal .e { font-size: .86rem; opacity: .85; margin: 10px 0 0; line-height: 1.4; }
</style>"""


def _goal_card(username, w, pages):
    """What a result program is for, how often to show up, and what to honestly expect."""
    from html import escape

    lines = [w["schedule"]] + ([w["also"]] if w.get("also") else [])
    st.html(GOAL_CSS + f'<div class="bs-goal"><div class="k">Goal</div><div class="g">{escape(w["goal"])}</div><ul>'
            + "".join(f"<li>{escape(x)}</li>" for x in lines)
            + "<li>Missed a day? Pick the next free one. Showing up 3 times a week is what counts, not which days.</li>"
            + f'</ul><p class="e">{escape(w["expect"])}</p></div>')
    if w.get("skill"):
        lad = sk.all_ladders(session_data.custom_skills(username)).get(w["skill"])
        if lad and st.button(f"See the {lad['title']} steps in Skills", icon=":material/trending_up:",
                             key="tpl_skill", width="stretch"):
            mine = w["skill"] in session_data.skills(username)
            st.session_state["sk_view"] = ("skill" if mine else "about", w["skill"])
            st.switch_page(pages["skills"])


def _for_goal(note):
    """What this workout can and can't do for the goal it's named for, and when to expect change (targets.goal_note).
    Every line here is backed by the sources listed under it in Why it works."""
    st.markdown("##### For your goal")
    st.markdown(f"**{note['title']}**\n\n" + "\n".join(f"- {x}" for x in note["lines"]))
    if note["tip"]:
        st.markdown(f"**For this workout:** {note['tip']}")
    st.caption("  ".join(note["expect"]["lines"]))


def _pick_day(day):
    _go("lineup", t_day=day)  # keep any lineup the person already chose for this day


# --- step: your lineup -------------------------------------------------------------------
def _virtual_lift(name):
    ex = find_exercise(name)
    return {"exercise": name, "day_type": training.guess_day_type(ex) if ex else "upper", "pr_weight": None,
            "pr_reps": None, "rep_low": 8, "rep_high": 12, "sets": 3}


def _plan(username, names):
    unit = session_data.unit(username)
    lifts = {l["exercise"]: l for l in session_data.lifts(username)}
    sets = training.strength_sets(session_data.all_sets(username))
    sessions = training.group_sessions(sets)
    feels = session_data.settings(username).get("feels", {})
    plan = []
    tpl = st.session_state.get("t_template") or {}
    for name in names:
        lift = lifts.get(name) or _virtual_lift(name)  # anything from the library can be trained
        if name in tpl:  # a curated workout or saved routine sets its own sets and rep range
            lift = {**lift, **tpl[name]}
        history = training.lift_history(sets, name)
        if history:
            days_off = training.days_since(history[0]["performed_at"])
        elif sessions:
            days_off = training.days_since(sessions[0]["performed_at"])
        else:
            days_off = st.session_state.get("t_days_off", 0)
        plan.append((lift, training.suggest(lift, history, days_off, unit, feel=feels.get(name))))
    return plan


def lineup_view(username, pages):
    """A day type was picked (Upper, Lower, Full, Build your own). If a workout is already going, offer to resume it
    first; otherwise pick today's lifts and open the ready page, where everything can be changed."""
    day = st.session_state.get("t_day", "full")
    lifts = session_data.lifts(username)
    if "sess" in st.session_state:
        sess = st.session_state["sess"]
        n_done = sum(1 for i in sess["items"] for r in i["rows"] if r["d"])
        st.button("Back", icon=":material/arrow_back:", on_click=_go, args=("day",))
        st.title("You have a workout going", anchor=False)
        st.caption(f"{sess.get('source') or 'Workout'}  ·  {n_done} set{'s' if n_done != 1 else ''} logged. "
                   "Nothing is lost if you resume.")
        if st.button("Start a new one instead", icon=":material/restart_alt:", key="wk_new",
                     help="This replaces the workout in progress."):
            st.session_state.pop("sess", None)
            session_data.clear_live(username)
            st.rerun()
        st.html(SESSION_CSS)
        with st.container(key="bs-donebar"):
            if st.button("Resume workout", type="primary", icon=":material/play_arrow:", key="wk_resume", width="stretch"):
                _go("session")
                st.rerun()
        return
    pool = lifts if day in ("full", "custom") else [l for l in lifts if l["day_type"] in (day, "core")]
    chosen = [n for n in training.pick_lineup(lifts, "full" if day == "custom" else day, session_data.all_sets(username),
                                              LINEUP_SIZE) if n in {l["exercise"] for l in pool}]
    chosen += [n for n in st.session_state.pop("t_extras", []) if n not in chosen]
    if day == "custom":
        st.session_state.setdefault("t_source", "Your lifts")
    _begin(username, chosen)
    st.rerun()


def _expand_skill_blocks(username, chosen):
    """'Skill: <id>' in a playlist becomes that skill's drills and then your current step, in place. Each part gets
    its own name, picture (library demo) and target; the step is tagged so finishing it counts as a practice."""
    if not any(n.startswith("Skill: ") for n in chosen):
        return chosen, {}
    ladders = sk.all_ladders(session_data.custom_skills(username))
    states = session_data.skills(username)
    out, tpl = [], {}
    for n in chosen:
        lad = ladders.get(n[7:]) if n.startswith("Skill: ") else None
        if not n.startswith("Skill: "):
            out.append(n)
            continue
        if not lad or n[7:] not in states:
            continue
        i = min(states[n[7:]]["step"], len(lad["steps"]) - 1)
        parts = [(d, False) for d in (lad.get("drills") or [])] + [(lad["steps"][i], True)]
        for part, is_step in parts:
            label = part["name"] if part["name"] not in out else f"{part['name']} ({lad['title']})"
            out.append(label)
            tpl[label] = {"sets": int(part["sets"]), "rep_low": int(part["target"]), "rep_high": int(part["target"]),
                          "hold": part.get("kind") == "hold", "media": part.get("library"), "skill_part": lad["id"],
                          "per_side": bool(part.get("per_side")),
                          **({"skill": lad["id"]} if is_step else {})}
    return out, tpl


def _make_items(username, chosen):
    """Session items for these exercise names: today's suggested sets, reps and weight for each."""
    unit = session_data.unit(username)
    sets = session_data.all_sets(username)
    items = []
    light = bool(st.session_state.pop("t_light", False))  # "Not feeling it today": half the sets, a bit lighter
    mine = session_data.settings(username).get("ex_prefs") or {}  # your own hold times and sets, remembered
    for lift, sug in _plan(username, chosen):
        pref = mine.get(lift["exercise"]) or {}
        if lift.get("hold"):  # a stretch or plank: hold for the time, no reps or weight to beat
            sug = {**sug, "weight": None, "reps": int(pref.get("target") or lift.get("rep_low") or 30), "tag": "repeat",
                   "reason": "Ease in, breathe, and hold. Mild tension is right; stop if it hurts."}
        elif lift.get("skill_part") or lift.get("phase"):  # skill parts, warm-up moves: own target, no weight
            sug = {**sug, "weight": None, "reps": int(lift.get("rep_low") or 5), "tag": "repeat",
                   "reason": "Part of your skill practice. Hit the target on every set to count it toward moving up."}
        if pref.get("sets"):
            sug = {**sug, "sets": int(pref["sets"])}
        elif sug["tag"] == "start" and not sug["weight"] and is_bodyweight(lift["exercise"]):
            sug = {**sug, "reason": "First time: do as many reps as you can with good form, then log them."}
        w = float(round(training.to_unit(sug["weight"], unit), 1)) if sug["weight"] else 0.0
        if light:
            w = float(round(w * 0.9)) if w else 0.0
            sug = {**sug, "sets": max(1, (sug["sets"] + 1) // 2), "reason": "Lighter day: fewer sets, a little lighter."}
        items.append({
            "uid": uuid.uuid4().hex[:8], "exercise": lift["exercise"], "lift": lift, "sug": sug, "step": float(training.step(lift["day_type"], unit)),
            "prev": [s for s in sets if s["exercise"] == lift["exercise"]],
            "rows": [{"w": w, "r": sug["reps"], "d": False} for _ in range(sug["sets"])],
        })
    return items


def _begin(username, chosen):
    """Set up a workout and open its ready page: what's in it, a warm-up offer, and an editable plan.
    The clock starts only when you tap Start workout."""
    chosen, block_tpl = _expand_skill_blocks(username, chosen)
    if block_tpl:
        st.session_state["t_template"] = {**(st.session_state.get("t_template") or {}), **block_tpl}
    items = _make_items(username, chosen)
    st.session_state["sess"] = {
        "id": uuid.uuid4().hex, "day": st.session_state.get("t_day", "full"), "unit": session_data.unit(username),
        "started": None, "ready": True, "items": items, "notified": set(),
        "source": st.session_state.pop("t_source", None),
        "from": st.session_state.pop("t_from_page", None),  # where it was started: Back and Done return there
    }
    st.session_state.pop("t_template", None)
    for k in [k for k in st.session_state if str(k).startswith("pe:")]:
        del st.session_state[k]
    st.session_state["t_phase"] = "session"
    st.session_state["t_go_session"] = True
    ui.to_top()
    session_data.save_live(username, st.session_state["sess"])


# --- logging: one exercise at a time ------------------------------------------------------------
# "Go easy on" areas from onboarding, matched to the exercise library's muscles and categories.
AREA_MUSCLES = {"Knee": {"quadriceps"}, "Shoulder": {"shoulders"}, "Lower back": {"lower back"}, "Wrist": {"forearms"},
                "Hip": {"abductors", "adductors", "glutes"}, "Ankle": {"calves"}, "Neck": {"neck"}}
JUMPY = {"Knee", "Ankle"}  # jumping (plyometric) moves load these most


def easy_on(name, areas):
    """Which of the person's flagged areas this exercise loads, as words ('knee and ankle'), or ''."""
    ex = find_exercise(name) or {}
    muscles = set(ex.get("primaryMuscles") or []) | set(ex.get("secondaryMuscles") or [])
    hit = [a.lower() for a in areas
           if muscles & AREA_MUSCLES.get(a, set()) or (a in JUMPY and ex.get("category") == "plyometrics")
           or (a == "Wrist" and any(w in name.lower() for w in ("push", "plank", "handstand")))]
    return " and ".join(hit)


def rest_seconds(name):
    """Rest by exercise type: heavy barbell compounds longer, bodyweight shorter (see research.json)."""
    ex = find_exercise(name) or {}
    if ex.get("category") == "stretching":  # a stretch or mobility move: just change position and go on
        return 15
    eq = (ex.get("equipment") or "body only").lower()
    if eq in ("body only", "none", "other"):
        return 60
    return 150 if (ex.get("mechanic") == "compound" and eq == "barbell") else 90


amount = training.amount


def _best_hold(item):
    return max([int(s_["reps"]) for s_ in item["prev"]] or [0])


def _media_name(item):
    """The library exercise whose demo shows this item (a skill drill keeps its own name, the library's picture)."""
    return (item or {}).get("lift", {}).get("media") or (item or {}).get("exercise", "")


def _no_weight(item):
    lift = (item or {}).get("lift", {})
    return bool(lift.get("skill_part") or lift.get("phase"))


def _is_hold(item):
    return bool((item or {}).get("lift", {}).get("hold"))


def _per_side(name):
    n = name.lower()
    return any(w in n for w in ("side", "one ", "single", "lying crossover", "knee across", "runner", "dancer", "quad",
                                "hip flexor", "calf stretch", "glute"))


def is_bodyweight(name):
    ex = find_exercise(name) or {}
    return (ex.get("equipment") or "body only").lower() in ("body only", "none")


FEEL_KEY = {"Easy": "easy", "Just right": "right", "Hard": "hard", "Pain": "pain"}
FEEL_LABEL = {v: k for k, v in FEEL_KEY.items()}


def _item(sess, uid):
    return next(x for x in sess["items"] if x["uid"] == uid)


def _current(sess):
    """The exercise you're on: the one you jumped to, else the first with sets left."""
    focus = sess.get("focus")
    for it in sess["items"]:
        if it["uid"] == focus and any(not r["d"] for r in it["rows"]):
            return it
    return next((it for it in sess["items"] if any(not r["d"] for r in it["rows"])), None)


def _set_feel(uid, widget_key):
    _item(st.session_state["sess"], uid)["feel"] = FEEL_KEY.get(st.session_state.get(widget_key))


def _add_set(uid):
    rows = _item(st.session_state["sess"], uid)["rows"]
    rows.append({**rows[-1], "d": False})


def _done_set(uid, i):
    sess = st.session_state["sess"]
    item, sid, unit = _item(sess, uid), sess["id"], sess["unit"]
    row = item["rows"][i]
    row["w"] = float(st.session_state.get(f"{sid}:{uid}:{i}:w", row["w"]))
    row["r"] = int(st.session_state.get(f"{sid}:{uid}:{i}:r", row["r"]))
    row["d"] = True
    if _is_hold(item):  # a hold's record is time: your longest, once there's one to beat
        best = _best_hold(item)
        earlier = max([int(r["r"]) for n, r in enumerate(item["rows"]) if r["d"] and n != i] or [0])
        if best and row["r"] > max(best, earlier):
            st.toast(f"New best on {item['exercise']}: :violet[**{amount(0, row['r'], unit, 'hold')}**]",
                     icon=":material/emoji_events:")
    else:
        tracker = training.PRTracker(item["prev"], item["lift"].get("pr_weight"), item["lift"].get("pr_reps"))
        kind = None
        for r in item["rows"]:
            if r["d"] and r["r"] > 0:
                kind = tracker.add(training.from_unit(r["w"], unit), int(r["r"]))
        if kind:
            w = training.from_unit(row["w"], unit)
            what = "heaviest ever" if kind == "weight" else "most reps ever" if not w else "most reps at this weight"
            st.toast(f"New PR on {item['exercise']}: :violet[**{amount(w, row['r'], unit)}**] ({what})",
                     icon=":material/emoji_events:")
    for r in item["rows"]:
        if not r["d"]:
            r["w"] = row["w"]  # the next set starts from the weight you just used
    sess["rest"] = {"until": time.time() + rest_seconds(item["exercise"]), "uid": uid, "total": rest_seconds(item["exercise"])}
    import gifs
    gifs.new_round("rest")
    sess["last_done"] = {"uid": uid, "i": i}
    ui.to_top()   # the rest timer and the next set are at the top of the page: never leave a laptop scrolled halfway down
    session_data.save_live(st.session_state["username"], sess)  # kept even if the phone sleeps or the page reloads


def _skip_rest():
    st.session_state["sess"].pop("rest", None)
    ui.to_top()


def _add_rest(secs):
    rest = st.session_state["sess"].get("rest")
    if rest:
        rest["until"] = max(time.time() + 5, rest["until"] + secs)
        rest["total"] = max(5, int(rest.get("total") or 60) + secs)


def _to_end(uid):
    sess = st.session_state["sess"]
    sess["items"].append(sess["items"].pop(next(n for n, x in enumerate(sess["items"]) if x["uid"] == uid)))
    sess.pop("focus", None)
    sess.pop("rest", None)


def _focus(uid):
    sess = st.session_state["sess"]
    sess["focus"] = uid
    sess.pop("rest", None)


def _discard():
    st.session_state.pop("sess", None)
    session_data.clear_live(st.session_state["username"])
    _go("landing")


def _done_rows(item, unit):
    return [
        {"weight": training.from_unit(r["w"], unit), "reps": int(r["r"]), "row": r}
        for r in item["rows"] if r["d"] and r["r"] > 0
    ]


@st.dialog("Discard this workout?")
def _confirm_discard():
    st.write("Nothing from this workout will be saved.")
    if st.button("Yes, discard it", type="primary", key="t_discard_yes", width="stretch"):
        _discard()
        st.rerun()
    if st.button("Keep going", key="t_discard_no", width="stretch"):
        st.rerun()


@st.fragment(run_every=1)
def _rest_panel():
    sess = st.session_state.get("sess")
    rest = sess.get("rest") if sess else None
    if not rest:
        return
    left = int(rest["until"] - time.time())
    if left <= 0:
        sess.pop("rest", None)
        ui.ping()  # rest is over: a chime, so people can look away while resting
        st.rerun()
    item = _item(sess, rest["uid"])
    remaining = sum(1 for r in item["rows"] if not r["d"])
    nxt = "Breathe. Your next set is below." if remaining else "Exercise done. Next one is below."
    total = max(left, int(rest.get("total") or rest_seconds(item["exercise"])))
    pct = 100 * left / total if total else 0
    # the ring drains smoothly: a CSS animation from where it is now to empty, over the seconds left
    # (the CSS escapes \\3c and \\3e write < and >: a literal "<number>" looks like a tag and the style is dropped)
    st.html("<style>@property --p{syntax:'\\3c number\\3e';inherits:false;initial-value:0}"
            "@keyframes bsDrain{to{--p:0}}.bs-ring{width:min(62vw,230px);aspect-ratio:1;border-radius:50%;margin:1rem auto .4rem;display:grid;"
            "place-items:center;background:conic-gradient(var(--bs-accent-ink) calc(var(--p)*1%),var(--bs-accent-soft) 0);"
            "animation:bsDrain var(--left) linear forwards}.bs-ring>div{width:86%;aspect-ratio:1;border-radius:50%;background:var(--bs-page-bg);"
            "display:grid;place-items:center;text-align:center}.bs-ring .n{font-size:3.4rem;font-weight:750;letter-spacing:-.03em;"
            "font-variant-numeric:tabular-nums;line-height:1}.bs-ring .l{opacity:.65;font-size:.85rem;margin-top:.3rem}"
            ".bs-rest-l{text-align:center;opacity:.75;margin-bottom:.6rem}</style>"
            f"<div class='bs-ring' style='--p:{pct:.1f};--left:{max(left, 1)}s' role='timer' aria-label='{left} seconds of rest left'><div><div>"
            f"<div class='n'>{left // 60}:{left % 60:02d}</div><div class='l'>Rest</div></div></div></div>"
            f"<div class='bs-rest-l'>{nxt}</div>")
    import gifs
    gifs.show(st.session_state["username"], "rest", height=130)  # encouragement, and a G-rated GIF if switched on
    with st.container(key="bs-rest3"):
        c = st.columns(3)
        c[0].button("-15 s", key="t_rest_m", on_click=_add_rest, args=(-15,), width="stretch")
        c[1].button("+15 s", key="t_rest_p", on_click=_add_rest, args=(15,), width="stretch")
        if c[2].button("Skip rest", key="t_rest_s", type="primary", width="stretch"):
            _skip_rest()
            st.rerun()
    secs = rest_seconds(item["exercise"])
    why = "" if secs <= 15 else research.why("rest-strength" if secs >= 150 else "rest-hypertrophy")
    if why:
        st.caption("Why this long? " + why)
    elif secs <= 15:
        st.caption("A short pause to change position.")


SESSION_CSS = """
<style>
/* Live workout (focus mode): least decoration, biggest numbers, one next action pinned to the bottom. */
.bs-seg { display: flex; gap: 5px; margin: .2rem 0 .9rem; }
.bs-seg i { flex: 1; height: 5px; border-radius: 99px; background: rgba(139,92,246,.18); }
.bs-seg i.done { background: rgba(139,92,246,.55); }
.bs-seg i.now { background: var(--bs-grad); }
.bs-ex-h { font-size: 1.6rem; font-weight: 700; letter-spacing: -.02em; line-height: 1.15; margin: 0 0 .35rem; }
.bs-ex-sub { opacity: .75; margin: 0 0 .2rem; font-size: .95rem; }
.bs-ex-sub b { opacity: 1; }
.bs-sets { width: 100%; border-collapse: collapse; margin: .6rem 0 .4rem; font-variant-numeric: tabular-nums; }
.bs-sets th { font-size: .68rem; letter-spacing: .08em; text-transform: uppercase; opacity: .55; font-weight: 600; text-align: left; padding: 0 .4rem .35rem; }
.bs-sets td { padding: .55rem .4rem; border-top: 1px solid rgba(139,92,246,.16); font-size: .98rem; }
.bs-sets td.c, .bs-sets th.c { text-align: center; }
.bs-sets tr.up td { color: color-mix(in srgb, currentColor 55%, transparent); }
.bs-sets tr.now td { background: rgba(139,92,246,.10); font-weight: 650; }
.bs-sets tr.now td:first-child { border-radius: 10px 0 0 10px; } .bs-sets tr.now td:last-child { border-radius: 0 10px 10px 0; }
.bs-sets .tick { font-family: 'Material Symbols Rounded'; font-size: 20px; color: #7c3aed; font-weight: normal; }
.bs-sets .prev span { opacity: .6; font-weight: 500; }
.st-key-bs-pair [data-testid="stHorizontalBlock"], .st-key-bs-big [data-testid="stHorizontalBlock"], .st-key-bs-rest3 [data-testid="stHorizontalBlock"] { flex-wrap: nowrap !important; gap: .6rem; }
.st-key-bs-pair [data-testid="stColumn"], .st-key-bs-big [data-testid="stColumn"], .st-key-bs-rest3 [data-testid="stColumn"] { min-width: 0 !important; flex: 1 1 0 !important; width: auto !important; }
.st-key-bs-big label p { font-size: .78rem !important; letter-spacing: .06em; text-transform: uppercase; opacity: .65; font-weight: 600; }
.st-key-bs-big input { font-size: 1.9rem !important; font-weight: 700 !important; height: 64px; min-height: 64px !important; text-align: center; letter-spacing: -.02em; }
.st-key-bs-big [data-testid="stNumberInputContainer"] { height: 64px !important; }
.st-key-bs-big [data-testid="stNumberInputContainer"] > div { height: 100%; align-items: center; }
.st-key-bs-big [data-testid="stNumberInputContainer"] button { width: 44px; height: 100% !important; min-height: 0 !important; }
[data-testid="stLayoutWrapper"]:has(> .st-key-bs-donebar) { position: sticky; bottom: 0; z-index: 5; }
.st-key-bs-donebar { padding: .7rem 0 .9rem; margin-top: .3rem; background: transparent; }
/* The pinned bar is see-through, so it must let taps through to what's under it (a day pill, a list row);
   only its own buttons and text catch taps. */
[data-testid="stLayoutWrapper"]:has(> .st-key-bs-donebar), .st-key-bs-donebar, .st-key-bs-donebar > div { pointer-events: none; }
.st-key-bs-donebar button, .st-key-bs-donebar [data-testid="stCaptionContainer"], .st-key-bs-donebar a { pointer-events: auto; }
@media (max-width: 1023px) {
  header[data-testid="stHeader"], [data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"], [data-testid="stExpandSidebarButton"] { display: none !important; }
  .block-container { padding-top: 1rem !important; }
}
@media (max-width: 767px) {
  [data-testid="stImage"] img { max-height: 190px !important; object-fit: contain !important; border-radius: 16px; }
}
.st-key-bs-donebar button[kind="primary"] { height: 56px; border-radius: 999px !important; font-size: 1.05rem; }
.st-key-keep-sess-top[class*="st-key-keep-"] [data-testid="stHorizontalBlock"] { gap: .25rem; }
.st-key-keep-sess-top[class*="st-key-keep-"] [data-testid="stColumn"]:nth-child(1) { flex: 0 0 5.8rem !important; }
.st-key-keep-sess-top[class*="st-key-keep-"] [data-testid="stColumn"]:nth-child(2) { flex: 1 1 0 !important; }
.st-key-keep-sess-top [data-testid="stColumn"]:nth-child(2) * { text-align: center; justify-content: center; }
.st-key-keep-sess-top[class*="st-key-keep-"] [data-testid="stColumn"]:nth-child(3) { flex: 0 0 2.6rem !important; }
.st-key-keep-sess-top[class*="st-key-keep-"] [data-testid="stColumn"]:nth-child(4) { flex: 0 0 3.2rem !important; }
.st-key-keep-sess-top [data-testid="stColumn"]:nth-child(3) button span[data-testid="stIconMaterial"] { font-size: 30px; color: var(--bs-accent-ink); }
.bs-next { display: flex; align-items: center; gap: .9rem; padding: .8rem 0; border-top: 1px solid rgba(139,92,246,.16); border-bottom: 1px solid rgba(139,92,246,.16); margin: .4rem 0 .6rem; }
.bs-next img { width: 56px; height: 56px; border-radius: 12px; object-fit: cover; }
.bs-next .k { font-size: .7rem; letter-spacing: .12em; text-transform: uppercase; opacity: .6; font-weight: 600; }
.bs-next .t { font-weight: 650; }
.bs-next .d { opacity: .7; font-size: .9rem; }
</style>
"""


def _num(v):
    return f"{float(v):g}"


def _prev_session(item):
    """The sets from the last time you did this exercise, in order (for the PREVIOUS column)."""
    prev = item["prev"]
    if not prev:
        return []
    last = prev[-1]["session_id"]
    return sorted((p for p in prev if p["session_id"] == last), key=lambda p: p["set_no"])


def _set_table(item, unit, now_i, bw):
    """Every set of this exercise on one table: done (ticked), now (highlighted), still to do (faded)."""
    prev = _prev_session(item)
    hold = _is_hold(item)
    head = ('<tr><th>Set</th><th>Previous</th>' + ("" if bw else f'<th class="c">{unit}</th>')
            + f'<th class="c">{"Sec" if hold else "Reps"}</th><th class="c"></th></tr>')
    body = []
    for n, r in enumerate(item["rows"]):
        p = prev[n] if n < len(prev) else None
        ptxt = ("" if p is None else (f"{p['reps']} s" if hold else f"{p['reps']} reps" if bw else f"{_num(round(training.to_unit(p['weight'], unit), 1))} × {p['reps']}")) or "&ndash;"
        cls = "done" if r["d"] else "now" if n == now_i else "up"
        mark = '<span class="tick">check_circle</span>' if r["d"] else ""
        body.append(f'<tr class="{cls}"><td>{n + 1}</td><td class="prev"><span>{ptxt}</span></td>'
                    + ("" if bw else f'<td class="c">{_num(r["w"])}</td>') + f'<td class="c">{int(r["r"])}</td><td class="c">{mark}</td></tr>')
    st.html(f'<table class="bs-sets" aria-label="Sets for {html.escape(item["exercise"])}">{head}{"".join(body)}</table>')


NOW_CSS = """<style>
/* The set screen: the move fills the screen, the name sits in the middle, controls stay out of the way. */
.st-key-bs-stage { display: flex; justify-content: center; align-items: center; }
.st-key-bs-stage [data-testid="stElementContainer"] { width: auto !important; margin: 0 auto; }
.st-key-bs-stage [data-testid="stImage"] img { max-height: min(46vh, 420px) !important; width: auto !important; max-width: 100%;
  object-fit: contain !important; border-radius: 22px; margin: 0 auto; display: block; }
.st-key-bs-stage [data-testid="stImage"] { display: flex; justify-content: center; width: 100%; }
.bs-demo { display: flex; justify-content: center; }
.bs-demo.hold img { max-height: min(19vh, 170px); }
.bs-demo img { max-height: min(46vh, 420px); width: auto; max-width: 100%; object-fit: contain; border-radius: 22px; display: block; }
.bs-now { text-align: center; margin: .8rem 0 .2rem; }
.bs-now .nm { font-size: clamp(1.6rem, 6vw, 2.1rem); font-weight: 700; letter-spacing: -.02em; line-height: 1.12; }
.bs-now .st { opacity: .7; margin-top: .25rem; }
.bs-now .wk { margin-top: .2rem; font-size: .9rem; font-weight: 600; color: var(--bs-accent-ink); }
.bs-clock { text-align: center; font-variant-numeric: tabular-nums; font-size: clamp(3.4rem, 15vw, 4.6rem); font-weight: 750;
  letter-spacing: -.03em; line-height: 1; margin: .6rem 0 .2rem; }
.bs-clock.done { background: var(--bs-grad); -webkit-background-clip: text; background-clip: text; color: transparent; }
.bs-clock-l { text-align: center; opacity: .65; font-size: .9rem; margin-bottom: .4rem; }
.st-key-keep-bs-corner [data-testid="stHorizontalBlock"] { justify-content: space-between; }
.st-key-keep-bs-corner [data-testid="stColumn"] { flex: 0 0 auto !important; }
.bs-elapsed { text-align: center; font-variant-numeric: tabular-nums; font-weight: 650; }
.bs-elapsed small { display: block; font-size: .7rem; opacity: .6; font-weight: 500; }
</style>"""


def _workout_seconds(sess):
    """Time spent training: since Start workout, minus any time paused."""
    try:
        secs = (datetime.now() - datetime.fromisoformat(sess["started"])).total_seconds()
    except (KeyError, ValueError, TypeError):
        return 0
    paused = sess.get("paused_total", 0) + (time.time() - sess["paused_at"] if sess.get("paused_at") else 0)
    return max(0, int(secs - paused))


def _pause(sess):
    sess["paused_at"] = time.time()
    session_data.save_live(st.session_state["username"], sess)


def _resume(sess):
    gap = time.time() - sess.pop("paused_at", time.time())
    sess["paused_total"] = sess.get("paused_total", 0) + gap
    if sess.get("rest"):  # a rest that was running carries on from where it was
        sess["rest"]["until"] += gap
    session_data.save_live(st.session_state["username"], sess)


PAUSE_CSS = """<style>
.bs-paused { text-align: center; margin: 1.6rem 0 .6rem; }
.bs-paused .k { font-size: .78rem; font-weight: 700; letter-spacing: .12em; text-transform: uppercase; color: var(--bs-accent-ink); }
.bs-paused .n { font-size: clamp(3rem, 14vw, 4.2rem); font-weight: 800; letter-spacing: -.03em; font-variant-numeric: tabular-nums; line-height: 1.05; }
.bs-paused .d { opacity: .7; margin-top: .2rem; }
.st-key-bs-resume { display: flex; justify-content: center; margin: 1.2rem 0 1.4rem; }
.st-key-bs-resume [data-testid="stElementContainer"], .st-key-bs-resume .stButton { width: 100% !important;
  max-width: none !important; display: flex !important; justify-content: center; }
.st-key-bs-resume button { width: 132px !important; height: 132px; border-radius: 50% !important; padding: 0 !important;
  background: var(--bs-grad) !important; border: none !important; box-shadow: 0 10px 30px rgba(124,58,237,.35); }
.st-key-bs-resume button span[data-testid="stIconMaterial"] { font-size: 64px; color: #fff !important; margin: 0 !important; }
.st-key-bs-resume button p { display: none; }
</style>"""


@st.fragment(run_every=1)
def _paused_clock(sess):
    gap = int(time.time() - (sess.get("paused_at") or time.time()))
    st.html(f'<div class="bs-paused"><div class="k">Paused</div><div class="n">{gap // 60}:{gap % 60:02d}</div>'
            '<div class="d">Your workout clock and rest are on hold.</div></div>')


def _paused_view(username, sess, cur, done, total):
    """While paused: how long it's been, one big round Resume, what comes next, and the quieter options."""
    st.html(PAUSE_CSS)
    _paused_clock(sess)
    with st.container(key="bs-resume"):
        st.button("Resume", icon=":material/play_arrow:", key=f"{sess['id']}:resume", on_click=_resume, args=(sess,),
                  help="Resume the workout")
    st.html(f'<p style="text-align:center;font-weight:650;margin:0 0 1rem">Tap to resume  ·  {done} of {total} sets done</p>')
    if cur:
        _up_next(sess, cur)
    with st.container(key="keep-pause-more"):
        a, b = st.columns(2)
        if a.button("Edit plan", icon=":material/tune:", key=f"{sess['id']}:pplan", width="stretch"):
            _resume(sess)
            _open_editor(sess)
            st.rerun()
        if b.button("End workout", icon=":material/flag:", key=f"{sess['id']}:pend", width="stretch"):
            _resume(sess)
            _end_dialog(username, done, sess)


@st.fragment(run_every=1)
def _elapsed_clock():
    sess = st.session_state.get("sess")
    if not sess:
        return
    secs = _workout_seconds(sess)
    h, m = divmod(secs // 60, 60)
    st.html(f'<div class="bs-elapsed">{f"{h}:" if h else ""}{m:02d}:{secs % 60:02d}<small>workout time</small></div>')


@st.fragment(run_every=1)
def _hold_clock(key, target, value_key):
    """A countdown for a hold: start, pause, and a chime at zero. The seconds logged follow the clock."""
    t = st.session_state.setdefault(key, {"acc": 0.0, "t0": None, "rang": False})
    held = t["acc"] + (time.time() - t["t0"] if t["t0"] else 0)
    left = max(0, int(round(target - held)))
    if left == 0 and not t["rang"]:
        t.update(rang=True, acc=float(target), t0=None)
        st.session_state[value_key] = int(target)
        ui.ping()
        st.rerun(scope="app")
    ui.ring("#16A34A" if left == 0 else "#7C3AED", 100 * (1 - left / target) if target else 100,
            "Held" if left == 0 else "Holding" if t["t0"] else "Hold",
            f"{left // 60}:{left % 60:02d}", [f"{target} s hold"], small=True)
    st.html('<div style="text-align:center;opacity:.75;font-size:.9rem">'
            + ("Held. Tap Done." if left == 0 else "" if t["t0"] else "Tap play when you are in position") + "</div>")
    if t["t0"]:
        if st.button("Pause", icon=":material/pause:", key=f"{key}:pause", width="stretch"):
            t["acc"] += time.time() - t["t0"]
            t["t0"] = None
            st.session_state[value_key] = int(t["acc"])
            st.rerun()
    elif left > 0 and st.button("Resume" if t["acc"] else "Start hold", icon=":material/play_arrow:", key=f"{key}:go",
                                width="stretch"):
        t["t0"] = time.time()
        st.rerun()


BUILTIN = "__builtin__"   # the saved choice that means "the suggested list, not one of my playlists"


# Warm-ups (moving, about 5 minutes) and cool-downs (gentle holds), picked for the day's body area.
WARMUPS = {"upper": ["Arm Circles", "Shoulder Circles", "Dynamic Chest Stretch", "Inchworm"],
           "lower": ["Standing Hip Circles", "Front Leg Raises", "Side Leg Raises", "Bodyweight Squat"],
           "full": ["Arm Circles", "Standing Hip Circles", "Inchworm", "Bodyweight Squat"]}
COOLDOWNS = {"upper": ["Child's Pose", "Shoulder Stretch", "Triceps Stretch", "Seated Biceps"],
             "lower": ["Kneeling Hip Flexor", "Seated Floor Hamstring Stretch", "Lying Glute", "Standing Gastrocnemius Calf Stretch"],
             "full": ["Child's Pose", "Kneeling Hip Flexor", "Seated Floor Hamstring Stretch", "Shoulder Stretch"]}


def phase_offered(username, phase):
    """Whether to offer a warm-up / cool-down card before / after a strength workout (a switch in Library, on by default)."""
    return not (session_data.settings(username).get("phase_off") or {}).get(phase)


def _area(sess):
    """Which warm-up fits: the day type, else guessed from what's in the workout."""
    if sess["day"] in ("upper", "lower", "full"):
        return sess["day"]
    kinds = {x["lift"].get("day_type") for x in sess["items"] if not x["lift"].get("phase")}
    return "upper" if kinds <= {"upper", "core"} else "lower" if kinds <= {"lower"} else "full"


def _phase_source(username, sess, phase):
    """The playlist to use for this warm-up / cool-down, or None for the built-in list. A remembered choice wins; else
    warmups.pick() looks for the person's own warm-up playlist for today's body area."""
    import folders

    state = session_data.folder_state(username)
    saved = (session_data.settings(username).get("phase_pick") or {}).get(f"{phase}:{_area(sess)}")
    if saved == BUILTIN:
        return None
    src = warmups.pick(session_data.routines(username), lambda p: (folders.folder_of(state, p) or {}).get("name", ""),
                       phase, _area(sess), saved)
    return src if src and _playlist_moves(username, src) else None


def _playlist_moves(username, name):
    """(names, template) of a playlist's real moves (skill blocks left out), as warm-up / cool-down items."""
    by = {}
    for i in session_data.routine_items(username, name):
        by.setdefault(i["workout_name"], i)
    return [n for n in by if not n.startswith("Skill: ")], by


def _phase_items(username, sess, phase):
    """(names, template, source playlist or None) for the warm-up / cool-down that will be added."""
    src = _phase_source(username, sess, phase)
    if src:
        names, by = _playlist_moves(username, src)
        tpl = {}
        for n in names:
            hold = training.kind_of(n) == "hold"
            amt = int(by[n]["reps"] or (30 if hold else 10))
            tpl[n] = {"sets": int(by[n]["sets"] or 1), "rep_low": amt, "rep_high": amt, "hold": hold, "phase": phase}
        return names, tpl, src
    names = (WARMUPS if phase == "warmup" else COOLDOWNS)[_area(sess)]
    names = [n for n in names if n not in {x["exercise"] for x in sess["items"]}] or names
    amt = 10 if phase == "warmup" else 30
    return names, {n: {"sets": 1, "rep_low": amt, "rep_high": amt, "hold": phase == "cooldown", "phase": phase}
                   for n in names}, None


@st.dialog("Pick your own")
def _phase_dialog(username, sess, phase):
    """Choose what this warm-up / cool-down is: the built-in one, or any playlist you have. Remembered for this kind of day."""
    import folders

    state = session_data.folder_state(username)
    area = _area(sess)
    fit, rest = warmups.candidates(session_data.routines(username),
                                   lambda p: (folders.folder_of(state, p) or {}).get("name", ""), phase, area)
    kind = "warm-up" if phase == "warmup" else "cool-down"
    options = [BUILTIN] + fit
    now = _phase_source(username, sess, phase) or BUILTIN
    st.caption(f"Your {kind} playlists are first. We'll remember your choice for {area} days.")
    pick = st.radio("Use", options, index=options.index(now) if now in options else None, label_visibility="collapsed",
                    format_func=lambda o: f"Suggested {kind}" if o == BUILTIN else ui.md_escape(o))
    other = st.selectbox("Or any other playlist", rest, index=rest.index(now) if now in rest else None,
                         placeholder="Pick one of your playlists", format_func=ui.md_escape) if rest else None
    # the dropdown counts only when it was touched after the radio: whichever differs from what was saved wins
    pick = other if other and other != now and (pick == now or pick is None) else pick
    if st.button("Use this", type="primary", key=f"{sess['id']}:{phase}:use", width="stretch"):
        saved = dict(session_data.settings(username).get("phase_pick") or {})
        saved[f"{phase}:{area}"] = pick or now
        session_data.save_settings(username, phase_pick=saved)
        st.rerun()


def _add_phase(sess, phase):
    """Insert the warm-up (at the start) or cool-down (at the end). Logged as stretching, never as lifts."""
    username = st.session_state["username"]
    names, tpl, _src = _phase_items(username, sess, phase)
    st.session_state["t_template"] = tpl
    planned = _plan(username, names)
    st.session_state.pop("t_template", None)
    unit = sess["unit"]
    new = []
    for lift, sug in planned:
        target = int(lift.get("rep_low") or 10)
        n_sets = max(1, int(lift.get("sets") or 1))   # a playlist of your own says how many sets each move gets
        sug = {**sug, "weight": None, "reps": target, "sets": n_sets, "tag": "repeat",
               "reason": ("Easy and moving: just enough to feel warm. Then do 1 or 2 light sets of your first lift."
                          if phase == "warmup" else "Breathe out and ease in. Mild tension, never pain.")}
        new.append({"uid": uuid.uuid4().hex[:8], "exercise": lift["exercise"], "lift": lift, "sug": sug,
                    "step": float(training.step(lift["day_type"], unit)), "prev": [],
                    "rows": [{"w": 0.0, "r": target, "d": False} for _ in range(n_sets)]})
    if phase == "warmup":
        sess["items"] = new + sess["items"]
        sess["focus"] = new[0]["uid"]
    else:
        sess["items"] = sess["items"] + new
        sess["focus"] = new[0]["uid"]
    sess[f"{phase}_asked"] = True
    session_data.save_live(username, sess)


def _phase_offer(sess, phase, minis_for):
    """A small card: warm up first / cool down now. Add or skip; nothing is forced. Uses the person's own warm-up playlist
    when one fits (see warmups.pick), and 'Change' lets them pick any other."""
    username = st.session_state["username"]
    names, tpl, src = _phase_items(username, sess, phase)
    minis = prepare_minis([e for e in (find_exercise(n) for n in names) if e])
    imgs = "".join(f'<img src="{html.escape(minis[n])}" alt="">' for n in names if minis.get(n))
    title = "Warm up first" if phase == "warmup" else "Cool down"
    mins = warmups.minutes([(tpl[n]["sets"], tpl[n]["rep_low"], tpl[n]["hold"]) for n in names]) if names else 5
    why = research.get("warmup-stretch" if phase == "warmup" else "cooldown") or {}
    line = f"Your playlist: {src}" if src else ", ".join(names)
    st.html("<style>.bs-phase{border-radius:18px;padding:.9rem 1rem;background:var(--bs-accent-soft);margin:.2rem 0 .6rem}"
            ".bs-phase .im{display:flex;gap:6px;margin:.5rem 0}.bs-phase .im img{width:52px;height:52px;border-radius:12px;"
            "object-fit:cover}.bs-phase .t{font-weight:650}.bs-phase .d{font-size:.85rem;opacity:.75}</style>"
            f'<div class="bs-phase"><div class="t">{title} · about {mins} min</div><div class="im">{imgs}</div>'
            f'<div class="d">{html.escape(line)}</div></div>')
    with st.container(key=f"keep-phase-{phase}"):
        a, b = st.columns(2)
        if a.button("Add warm-up" if phase == "warmup" else "Add cool-down", type="primary", key=f"{sess['id']}:{phase}:add",
                    width="stretch", icon=":material/add:"):
            _add_phase(sess, phase)
            st.rerun()
        if b.button("Skip" if phase == "warmup" else "Finish now", key=f"{sess['id']}:{phase}:skip", width="stretch"):
            sess[f"{phase}_asked"] = True
            if phase == "cooldown":
                st.session_state["t_finish_now"] = True
            st.rerun()
        if st.button("Change " + ("warm-up" if phase == "warmup" else "cool-down"), type="tertiary", key=f"{sess['id']}:{phase}:chg",
                     icon=":material/swap_horiz:", width="stretch"):
            _phase_dialog(username, sess, phase)
    if why.get("source"):
        st.caption(f"{why['claim']} ([source]({why['source']}))")


def start_stretch(username, pages, area="full"):
    """A 5-minute stretch you can start any time (rest days, or after training): the cool-down holds."""
    names = COOLDOWNS.get(area, COOLDOWNS["full"])
    w = {"id": "rest-stretch", "title": "5-minute stretch", "focus": "stretch", "level": "Beginner", "equipment": "None",
         "exercises": [[n, 1, 30, 30, "hold"] for n in names]}
    _start_template(username, w)
    st.session_state["t_go_session"] = True
    ui.to_workout(pages)


def _swap_item(sess, uid, new_name):
    """Replace an exercise in today's workout with another for the same muscles. Sets you already did are kept."""
    username = st.session_state["username"]
    old = _item(sess, uid)
    done = [r for r in old["rows"] if r["d"]]
    lift_base = {k: old["lift"].get(k) for k in ("sets", "rep_low", "rep_high") if old["lift"].get(k)}
    st.session_state["t_template"] = {new_name: {**lift_base, "hold": bool(old["lift"].get("hold"))}}
    lift, sug = _plan(username, [new_name])[0]
    st.session_state.pop("t_template", None)
    if lift.get("hold"):
        sug = {**sug, "weight": None, "reps": int(old["sug"]["reps"]), "tag": "repeat", "reason": old["sug"]["reason"]}
    unit = sess["unit"]
    w = float(round(training.to_unit(sug["weight"], unit), 1)) if sug["weight"] else 0.0
    left = max(1, len(old["rows"]) - len(done))
    new = {"uid": uuid.uuid4().hex[:8], "exercise": new_name, "lift": lift, "sug": sug,
           "step": float(training.step(lift["day_type"], unit)),
           "prev": [x for x in session_data.all_sets(username) if x["exercise"] == new_name],
           "rows": [{"w": w, "r": sug["reps"], "d": False} for _ in range(left)]}
    i = next(n for n, x in enumerate(sess["items"]) if x["uid"] == uid)
    if done:  # keep what you did on the old one, and put the swap right after it
        old["rows"] = done
        sess["items"].insert(i + 1, new)
    else:
        sess["items"][i] = new
    sess["focus"] = new["uid"]
    session_data.save_live(username, sess)


@st.dialog("Options")
def _options_dialog(sess, uid):
    """Changes to the plan live here, out of the way of the set itself."""
    item = _item(sess, uid)
    name = item["exercise"]
    hold = _is_hold(item)
    st.markdown(f"**{ui.md_escape(name)}**")
    done_n = sum(1 for r in item["rows"] if r["d"])
    a, b = st.columns(2)
    n_sets = a.number_input("Sets", max(1, done_n), 10, len(item["rows"]), key=f"opt_sets_{uid}")
    target = (b.number_input("Hold (seconds)", 5, 600, int(item["sug"]["reps"]), 5, key=f"opt_t_{uid}") if hold
              else b.number_input("Reps to aim for", 1, 100, int(item["sug"]["reps"]), key=f"opt_t_{uid}"))
    remember = st.toggle("Remember for next time", value=True, key=f"opt_mem_{uid}",
                         help="Every future workout with this exercise starts with these numbers.")
    if st.button("Save changes", type="primary", icon=":material/check:", key=f"opt_save_{uid}", width="stretch"):
        rows = item["rows"]
        while len(rows) < n_sets:
            rows.append({**rows[-1], "d": False})
        while len(rows) > n_sets and not rows[-1]["d"]:
            rows.pop()
        item["sug"] = {**item["sug"], "reps": int(target), "sets": int(n_sets)}
        for r in rows:
            if not r["d"]:
                r["r"] = int(target)
        for k in [k for k in st.session_state if k.startswith(f"{sess['id']}:{uid}:")]:
            del st.session_state[k]  # the set screen picks up the new numbers
        if remember:
            username = st.session_state["username"]
            prefs = dict(session_data.settings(username).get("ex_prefs") or {})
            prefs[name] = {"sets": int(n_sets), **({"target": int(target)} if hold else {})}
            session_data.save_settings(username, ex_prefs=prefs)
        session_data.save_live(st.session_state["username"], sess)
        st.toast("Saved. Next time starts with these numbers." if remember else "Changed for today",
                 icon=":material/check_circle:")
        st.rerun()
    st.divider()
    if len([x for x in sess["items"] if any(not r["d"] for r in x["rows"])]) > 1:
        if st.button("Do it later", icon=":material/skip_next:", key=f"opt_later_{uid}", width="stretch",
                     help="Moves it to the end of today's list. It is not discarded."):
            _to_end(uid)
            st.rerun()
    alts = training.alternatives(name, load_exercises(), 3, avoid={x["exercise"] for x in sess["items"]}, hold=hold)
    if alts:
        st.markdown("**Swap for a similar exercise**")
        st.caption("Same main muscles. Sets you already did stay logged.")
        minis = prepare_minis([e for e in (find_exercise(a) for a in alts) if e])
        for n_, alt in enumerate(alts):
            ex = find_exercise(alt) or {}
            with st.container(key=f"keep-swap-{uid}-{n_}"):
                pic, text, act = st.columns([1, 4, 2], vertical_alignment="center")
                if minis.get(alt):
                    with pic:
                        ui.thumb(minis[alt], "sm")
                text.markdown(f"**{alt}**")
                text.caption(", ".join(m.capitalize() for m in (ex.get("primaryMuscles") or [])) + "  ·  "
                             + (ex.get("equipment") or "no equipment").replace("body only", "no equipment").capitalize())
                if act.button("Swap", key=f"opt_swap_{uid}_{n_}", width="stretch"):
                    _swap_item(sess, uid, alt)
                    st.toast(f"Swapped to {alt}", icon=":material/swap_horiz:")
                    st.rerun()
        st.divider()
    if st.button("Change today's plan", icon=":material/tune:", key=f"opt_lineup_{uid}", width="stretch"):
        _open_editor(sess)
        st.rerun()
    if st.button("Close", key=f"opt_close_{uid}", width="stretch", type="tertiary"):
        st.rerun()


def _set_panel(sess, item):
    sid, unit, uid = sess["id"], sess["unit"], item["uid"]
    sug, name = item["sug"], item["exercise"]
    i = next(n for n, r in enumerate(item["rows"]) if not r["d"])
    row = item["rows"][i]
    hold = _is_hold(item)
    bw = is_bodyweight(name) or hold or _no_weight(item)
    st.html(NOW_CSS)

    ex = find_exercise(_media_name(item))
    demo = anim_url(ex) if ex else None
    if ex and ui.link_demo(ex, height=240):  # a move kept as a link: that site's own player
        demo = None
    if demo:  # an <img>, not st.image: st.image re-encodes animated WebP and only the first frame was left
        st.html(f'<div class="bs-demo{" hold" if hold else ""}"><img src="{html.escape(demo)}" alt="{html.escape(name)} demo"></div>')
    note = formtips.motion_note(_media_name(item))
    if note:  # two photos can't show this motion: say so and show the steps right here
        st.caption(note)
        st.markdown("\n".join(f"{n}. {t}" for n, t in enumerate(formtips.steps(_media_name(item)), 1)))
    side = " each side" if hold and (_per_side(name) or item["lift"].get("per_side")) else ""
    tgt_key = f"{sid}:{uid}:{i}:tgt"       # a hold's target seconds: the person can change it, and the clock follows
    hold_secs = int(st.session_state.get(tgt_key) or sug["reps"])
    aim = (f"{hold_secs} second hold{side}" if hold
           else f"{sug['reps']}+ reps" + ("" if bw or not row["w"] else f" at {training.fmt_weight(training.from_unit(row['w'], unit), unit)}"))
    target = targets.move(_media_name(item)) or targets.move(name)
    st.html(f'<div class="bs-now"><div class="nm">{html.escape(name)}</div>'
            f'<div class="st">Set {i + 1} of {len(item["rows"])}  ·  {html.escape(aim)}</div>'
            + (f'<div class="wk">Works: {html.escape(target["area"])}</div>' if target else "") + '</div>')

    value_key = f"{sid}:{uid}:{i}:r"
    if hold:
        st.session_state.setdefault(value_key, int(row["r"]))
        _hold_clock(f"{sid}:{uid}:{i}:clock", hold_secs, value_key)
        with st.container(key="bs-big"):
            st.number_input("Hold for (seconds)", 5, 600, int(sug["reps"]), 5, key=tgt_key,
                            help="Change it any time: the clock above counts down from this.")
    if not hold:  # a hold is logged by its clock; reps (and weight) are typed
        with st.container(key="bs-big"):
            c = st.columns(2 if not bw else 1)
            if not bw:
                c[0].number_input(f"Weight ({unit})", 0.0, 2000.0, float(row["w"]), float(item.get("step") or 5.0), format="%g", key=f"{sid}:{uid}:{i}:w")
            c[-1].number_input("Reps", 0, 100, int(row["r"]), 1, key=value_key)
    with st.container(key="keep-bs-corner"):
        a, b = st.columns(2)
        with a:
            formtips.render(name, f"{sid}{uid}")
        if b.button("Options", icon=":material/more_horiz:", key=f"{sid}:{uid}:opts", type="tertiary"):
            _options_dialog(sess, uid)
    ready = bw or float(st.session_state.get(f"{sid}:{uid}:{i}:w", row["w"])) > 0
    with st.container(key="bs-donebar"):
        st.button(f"Done with set {i + 1}", type="primary", width="stretch", icon=":material/check:", key=f"{sid}:{uid}:{i}:done",
                  on_click=_done_set, args=(uid, i), disabled=not ready)
        if not ready:
            st.caption("Pick a weight above zero to log this set.")

    # below the fold: the coaching notes and every set of this exercise
    if not item["prev"] and not bw:
        st.caption(f"First time. Pick a weight you could lift for {sug['reps']} reps with 2 or 3 left in the tank.")
    else:
        st.caption(("" if hold else TAG_TEXT[sug["tag"]] + ". ") + sug["reason"])
    if target:  # why this move is in the workout, under the coaching note
        e = research.get(target.get("research") or "") or {}
        link = f" ([source]({e['source']}))" if e.get("source") and e.get("status") == "verified" else ""
        st.caption(f"Why this move: {target['job']}{link}")
    care = easy_on(name, session_data.settings(st.session_state["username"]).get("injury_areas") or [])
    if care:
        st.caption(f"You asked to go easy on your {care}. Keep the range comfortable, and skip it or swap it "
                   "(Options) if it hurts.")
    _set_table(item, unit, i, bw)


def _plan_list(sess, cur):
    unit = sess["unit"]
    st.markdown("##### Today's plan")
    exercises = [find_exercise(_media_name(x)) for x in sess["items"]]
    minis = prepare_minis([e for e in exercises if e])
    for it in sess["items"]:
        n_done, n = sum(1 for r in it["rows"] if r["d"]), len(it["rows"])
        state = "Done" if n_done == n else "Now" if cur and it["uid"] == cur["uid"] else f"{n_done}/{n} sets"
        with st.container(key=f"keep-plan-{it['uid']}"):
            pic, text, act = st.columns([1, 5, 2])
            if minis.get(_media_name(it)):
                with pic:
                    ui.thumb(minis[_media_name(it)], "sm")
            text.markdown(f"**{it['exercise']}**")
            text.caption(f"{state}  ·  {len(it['rows'])} × {int(it['rows'][0]['r'])}" + (" s" if _is_hold(it) else "")
                         + ("" if is_bodyweight(it["exercise"]) or _no_weight(it) or not it['rows'][0]['w'] else f" @ {training.fmt_weight(training.from_unit(it['rows'][0]['w'], unit), unit)}"))
            if n_done < n and not (cur and it["uid"] == cur["uid"]):
                act.button("Do now", key=f"t_focus_{it['uid']}", on_click=_focus, args=(it["uid"],), width="stretch")


@st.dialog("End this workout?")
def _end_dialog(username, done, sess):
    if done:
        st.write(f"You've logged {done} set{'s' if done != 1 else ''}. Finish to save them, or keep going.")
        if st.button("Finish and save", type="primary", key="t_end_finish", width="stretch"):
            st.session_state["t_finish_now"] = True
            st.rerun()
    else:
        st.write("Nothing is logged yet, so there's nothing to save.")
    if st.button("Keep going", key="t_end_keep", width="stretch"):
        st.rerun()
    if st.button("Discard workout", type="tertiary", icon=":material/delete:", key="t_end_discard", width="stretch"):
        _discard()
        st.rerun()


def _up_next(sess, cur):
    """While resting: the very next set, with its picture, so there is never a 'what now?' moment."""
    unit = sess["unit"]
    i = next(n for n, r in enumerate(cur["rows"]) if not r["d"])
    row = cur["rows"][i]
    ex = find_exercise(_media_name(cur))
    img = mini_url(ex) if ex else None
    what = (f"{int(row['r'])} s hold" if _is_hold(cur) else f"{int(row['r'])} reps" if is_bodyweight(cur["exercise"]) or _no_weight(cur) else f"{training.fmt_weight(training.from_unit(row['w'], unit), unit)} × {int(row["r"])}")
    st.html('<div class="bs-next">' + (f'<img src="{img}" alt="">' if img else "")
            + f'<div><div class="k">Up next</div><div class="t">{html.escape(cur["exercise"])}</div>'
            f'<div class="d">Set {i + 1} of {len(cur["rows"])}  ·  {what}</div></div></div>')


PLAN_CSS = """<style>
div[class*='st-key-keep-plan-hd-'] div[data-testid='stHorizontalBlock'] > div[data-testid='stColumn']:nth-child(3){flex:1 1 auto !important}
div[class*='st-key-keep-plan-hd-'] div[data-testid='stHorizontalBlock'] > div[data-testid='stColumn']:not(:nth-child(3)){flex:0 0 auto !important;width:auto !important}
[class*='st-key-keep-plan-hd-'] button{min-height:38px;padding:0 .55rem}
[class*='st-key-bs-mv-'] { gap: 2px !important; }
[class*='st-key-bs-mv-'] button { min-height: 26px !important; height: 26px; width: 34px; padding: 0 !important; border: none !important;
  background: transparent !important; }
[class*='st-key-bs-mv-'] button:disabled { opacity: .25; }
.bs-pname{font-weight:650;line-height:1.25}.bs-pname small{display:block;font-weight:500;opacity:.7;font-size:.82rem}
.bs-ready-meta{opacity:.75;margin:-.3rem 0 .4rem}
</style>"""


def _session_minutes(sess):
    return _minutes([(x["exercise"], len(x["rows"])) for x in sess["items"]])


def _move(sess, i, d):
    j = i + d
    if 0 <= j < len(sess["items"]):
        sess["items"][i], sess["items"][j] = sess["items"][j], sess["items"][i]
        session_data.save_live(st.session_state["username"], sess)


def _remove(sess, uid):
    sess["items"] = [x for x in sess["items"] if x["uid"] != uid]
    session_data.save_live(st.session_state["username"], sess)


def _plan_editor(username, sess):
    """Today's plan, editable: sets, reps (or seconds) and weight for each move, move it up or down, remove it,
    or add more. Sets you already did stay as they are."""
    st.html(PLAN_CSS)
    unit = sess["unit"]
    items = sess["items"]
    minis = prepare_minis([e for e in (find_exercise(_media_name(x)) for x in items) if e])
    if not items:
        st.caption("Nothing in today's plan yet. Add an exercise to start.")
    for i, it in enumerate(items):
        uid = it["uid"]
        done_n = sum(1 for r in it["rows"] if r["d"])
        hold, bw = _is_hold(it), is_bodyweight(it["exercise"]) or _no_weight(it)
        tag = "Warm-up" if it["lift"].get("phase") == "warmup" else "Cool-down" if it["lift"].get("phase") == "cooldown" else ""
        state = f"{done_n} of {len(it['rows'])} sets done" if done_n else tag
        with st.container(key=f"keep-plan-hd-{uid}"):  # reorder handle (stacked arrows) | picture | name | remove
            mv, pic, nm, sw, x = st.columns([1, 1, 5, 1, 1], vertical_alignment="center")
            with mv, st.container(key=f"bs-mv-{uid}"):
                st.button("", icon=":material/keyboard_arrow_up:", key=f"pe:{uid}:up", help="Move up", disabled=i == 0,
                          on_click=_move, args=(sess, i, -1))
                st.button("", icon=":material/keyboard_arrow_down:", key=f"pe:{uid}:dn", help="Move down",
                          disabled=i == len(items) - 1, on_click=_move, args=(sess, i, 1))
            with pic:
                ui.thumb(minis[_media_name(it)], "sm") if minis.get(_media_name(it)) else ui.icon_thumb("fitness_center")
            nm.html(f'<div class="bs-pname">{html.escape(it["exercise"])}' + (f"<small>{html.escape(state)}</small>" if state else "") + "</div>")
            if sw.button("", icon=":material/swap_horiz:", key=f"pe:{uid}:sw", help="Swap for a similar exercise"):
                import exercise_picker
                exercise_picker.swap_dialog(it["exercise"], hold, [x_["exercise"] for x_ in items],
                                            lambda new, u=uid: _swap_item(sess, u, new))
            x.button("", icon=":material/close:", key=f"pe:{uid}:rm", help="Remove" if not done_n else "Has logged sets",
                     disabled=bool(done_n), on_click=_remove, args=(sess, uid))
        open_rows = [r for r in it["rows"] if not r["d"]]
        first = open_rows[0] if open_rows else it["rows"][-1]
        with st.container(key=f"keep-plan-amt-{uid}"):
            cols = st.columns(2 if bw else 3)
            n = int(cols[0].number_input("Sets", max(1, done_n), 10, len(it["rows"]), key=f"pe:{uid}:n"))
            r = int(cols[1].number_input("Seconds" if hold else "Reps", 1, 600 if hold else 100, int(first["r"]),
                                         5 if hold else 1, key=f"pe:{uid}:r"))
            w = (float(cols[2].number_input(f"Weight ({unit})", 0.0, 2000.0, float(first["w"]), float(it.get("step") or 5.0),
                                            format="%g", key=f"pe:{uid}:w")) if not bw else 0.0)
        changed = n != len(it["rows"]) or any(row["r"] != r or (not bw and row["w"] != w) for row in open_rows)
        if changed:
            rows = it["rows"]
            while len(rows) < n:
                rows.append({"w": w, "r": r, "d": False})
            while len(rows) > n and not rows[-1]["d"]:
                rows.pop()
            for row in rows:
                if not row["d"]:
                    row["r"], row["w"] = r, (w if not bw else row["w"])
            it["sug"] = {**it["sug"], "reps": r, "sets": n}
            for k in [k for k in st.session_state if str(k).startswith(f"{sess['id']}:{uid}:")]:
                del st.session_state[k]  # the set screen picks up the new numbers
            session_data.save_live(username, sess)
        if i < len(items) - 1:
            st.divider()
    st.write("")
    if st.button("Add exercises", icon=":material/add:", key=f"pe:{sess['id']}:add"):
        _add_dialog(username, sess)


@st.dialog("Add exercises", width="large")
def _add_dialog(username, sess):
    """The same picker as New playlist. What's already in today's plan shows ticked."""
    import exercise_picker

    found, _ = exercise_picker.search(username, load_exercises(), "pa")
    have = {x["exercise"]: x for x in sess["items"]}
    shown = found[:25 * st.session_state.get("pa_page", 1)]
    minis = prepare_minis(shown)
    st.caption(f"{len(found)} exercises, A to Z. {len(have)} already in today's plan.")
    for e in shown:
        on = e["name"] in have
        locked = on and any(r["d"] for r in have[e["name"]]["rows"])
        opened, _ = ui.tap_row(f"pa-{ui.row_key(e)}", minis.get(e["name"]), e["name"], exercise_picker.describe(e),
                               end="check_circle" if on else "add_circle", end_on=on)
        if opened and not locked:
            if on:
                _remove(sess, have[e["name"]]["uid"])
            else:
                sess["items"].extend(_make_items(username, [e["name"]]))
                session_data.save_live(username, sess)
            st.rerun(scope="fragment")
    if len(found) > len(shown) and st.button(f"Show more ({len(found) - len(shown)} left)", key="pa_more"):
        st.session_state["pa_page"] = st.session_state.get("pa_page", 1) + 1
        st.rerun(scope="fragment")
    if st.button("Done", type="primary", key="pa_done", width="stretch"):
        st.session_state.pop("pa_page", None)
        st.rerun()


def _open_editor(sess):
    sess["editing"] = True
    ui.to_top()
    for k in [k for k in st.session_state if str(k).startswith("pe:")]:
        del st.session_state[k]


def _cancel_ready(pages):
    back = (st.session_state.pop("sess", None) or {}).get("from")
    session_data.clear_live(st.session_state["username"])
    if back and pages and back in pages:
        st.switch_page(pages[back])
    _go("day")


def _ready_view(username, sess, pages):
    """Before the clock starts: the workout at a glance, a warm-up offer, and the plan you can still change."""
    import body_map

    if st.button("Back", icon=":material/arrow_back:", key=f"{sess['id']}:rback"):
        _cancel_ready(pages)
        st.rerun()
    main = [x for x in sess["items"] if not x["lift"].get("phase")]
    title = sess.get("source") or dict((k, l) for k, _, l in DAYS).get(sess["day"], "Your workout")
    st.title(title, anchor=False)
    n = len(sess["items"])
    st.html(f'<div class="bs-ready-meta">{n} move{"s" if n != 1 else ""}  ·  about {_session_minutes(sess)} min</div>')
    m, a = body_map.muscles_for([e for e in (find_exercise(_media_name(x)) for x in main) if e])
    if m:
        st.markdown(body_map.works_line(m, a))
    strength_day = sess["day"] not in ("stretch", "cardio") and main and not all(_is_hold(x) for x in main)
    if strength_day and not sess.get("warmup_asked") and phase_offered(username, "warmup"):
        _phase_offer(sess, "warmup", None)
    st.markdown("##### Today's plan")
    _plan_editor(username, sess)
    st.html(SESSION_CSS)
    with st.container(key="bs-donebar"):
        if st.button("Start workout", type="primary", icon=":material/play_arrow:", key=f"{sess['id']}:go",
                     width="stretch", disabled=not sess["items"]):
            sess.update(ready=False, warmup_asked=True, started=datetime.now().isoformat(timespec="seconds"))
            ui.to_top()
            session_data.save_live(username, sess)
            st.rerun()


def _edit_view(username, sess):
    """Change the plan in the middle of a workout, without starting over."""
    st.markdown("### Change today's plan")
    st.caption("Reorder, change numbers, remove or add. Sets you already did stay logged.")
    _plan_editor(username, sess)
    st.html(SESSION_CSS)
    with st.container(key="bs-donebar"):
        if st.button("Back to the workout", type="primary", icon=":material/check:", key=f"{sess['id']}:edone",
                     width="stretch"):
            sess.pop("editing", None)
            ui.to_top()
            session_data.save_live(username, sess)
            st.rerun()


def session_view(username, pages=None):
    st.session_state["_focus_mode"] = True  # no tab bar: the workout gets the whole screen, End is always at the top
    st.html(SESSION_CSS)
    st.html(NOW_CSS)  # the top bar clock and the set screen share these styles
    sess = st.session_state["sess"]
    for it in sess["items"]:
        it.setdefault("uid", uuid.uuid4().hex[:8])
    if sess.get("ready"):
        _ready_view(username, sess, pages)
        return
    unit = sess["unit"]
    items = sess["items"]
    total = sum(len(i["rows"]) for i in items)
    done = sum(len(_done_rows(i, unit)) for i in items)
    cur = _current(sess)

    paused = bool(sess.get("paused_at"))
    with st.container(key="keep-sess-top"):
        a, m, p, b = st.columns([1, 1.4, .4, .6], vertical_alignment="center")
        if a.button("End", icon=":material/close:", key=f"{sess['id']}:end", type="tertiary"):
            _end_dialog(username, done, sess)
        with m:
            _elapsed_clock()
        if not paused:
            p.button("", icon=":material/pause_circle:", key=f"{sess['id']}:pause", type="tertiary",
                     on_click=_pause, args=(sess,), help="Pause the workout")
        b.html(f'<div style="text-align:right;font-variant-numeric:tabular-nums;font-weight:650">{done}/{total}'
               f'<small style="display:block;font-size:.7rem;opacity:.6;font-weight:500">sets</small></div>')
    segs = "".join(
        f'<i class="{"done" if all(r["d"] for r in it["rows"]) else "now" if cur and it["uid"] == cur["uid"] else ""}"></i>'
        for it in items)
    st.html(f'<div class="bs-seg" role="img" aria-label="{done} of {total} sets done">{segs}</div>')

    resting = sess.get("rest") and sess["rest"]["until"] > time.time()
    strength_day = sess["day"] not in ("stretch", "cardio") and not all(_is_hold(x) for x in items)
    offered = None
    uname = st.session_state.get("username", "")
    if strength_day and done == 0 and not sess.get("warmup_asked") and not resting and phase_offered(uname, "warmup"):
        offered = "warmup"
    elif strength_day and cur is None and not resting and not sess.get("cooldown_asked"):
        if phase_offered(uname, "cooldown"):
            offered = "cooldown"
        else:  # switched off in Library: go straight to finishing, as if you had tapped "Finish now"
            sess["cooldown_asked"] = True
            st.session_state["t_finish_now"] = True
    if sess.get("editing"):
        _edit_view(username, sess)
        return
    if paused:  # one clear thing to do while paused: a big Resume, how long it's been, and what's next
        _paused_view(username, sess, cur, done, total)
        return
    if offered:  # one thing at a time: the offer takes the place of the set screen
        _phase_offer(sess, offered, None)
    elif resting:
        _rest_panel()
        if cur:
            _up_next(sess, cur)
    elif cur:
        _set_panel(sess, cur)
    else:
        st.success("Every set is done. Nice work. Finish to save it.", icon=":material/check_circle:")

    done_item = _item(sess, sess["last_done"]["uid"]) if sess.get("last_done") and any(
        x["uid"] == sess["last_done"]["uid"] for x in items) else None
    feel_item = done_item or cur
    main_lift = feel_item and not (feel_item["lift"].get("phase") or feel_item["lift"].get("skill_part"))
    if main_lift and not _is_hold(feel_item) and any(r["d"] for r in feel_item["rows"]) and (resting or not cur or cur["uid"] == feel_item["uid"]):
        fk = f"{sess['id']}:{feel_item['uid']}:feel"
        st.segmented_control(f"How did {feel_item['exercise']} feel?", formtips.FEELS, key=fk, help=formtips.FEEL_HELP,
                             default=FEEL_LABEL.get(feel_item.get("feel")), on_change=_set_feel, args=(feel_item["uid"], fk))

    st.write("")
    _plan_list(sess, cur)
    st.write("")
    finish = st.button("Finish workout", type="primary" if not cur else "secondary", width="stretch", disabled=done == 0,
                       icon=":material/flag:")
    if done == 0:
        st.caption("Each set is saved when you tap Done. Sets you skip aren't.")
    if st.button("Change today's plan", icon=":material/tune:", key=f"{sess['id']}:lineup", type="tertiary"):
        _open_editor(sess)
        st.rerun()  # your logged sets stay

    if finish or st.session_state.pop("t_finish_now", False):
        with st.spinner("Saving your workout..."):
            summary = _finish(username, sess)
        import gifs
        gifs.new_round("done")
        gifs.new_round("pr")
        st.session_state.update(t_summary=summary, t_phase="landing")
        st.session_state.pop("sess", None)
        session_data.clear_live(username)
        st.session_state.pop("cel_saved", None)
        ui.forget("t_lineup_")  # next workout starts from a fresh, rotated lineup
        st.session_state.pop("t_extras", None)
        st.rerun()


def _count_skill_practice(username, lid, results):
    """A skill block's step, done inside a workout, counts as a practice: same 2-in-a-row rule as Skills."""
    lad = sk.all_ladders(session_data.custom_skills(username)).get(lid)
    states = dict(session_data.skills(username))
    if not lad or lid not in states or not results:
        return ""
    gs = states[lid]
    step = lad["steps"][min(gs["step"], len(lad["steps"]) - 1)]
    ev = sk.evaluate(step, results)
    new, event = sk.advance(gs, ev["hit"], len(lad["steps"]))
    states[lid] = new
    session_data.save_skills(username, states)
    if event == "level_up":
        return f"{lad['title']}: up to {lad['steps'][new['step']]['name']}"
    if event == "complete":
        return f"{lad['title']}: goal reached"
    if event == "clear":
        return f"{lad['title']}: target hit, once more to move up"
    return f"{lad['title']}: practice logged"


def _finish(username, sess):
    unit = sess["unit"]
    performed_at = datetime.now().isoformat(timespec="seconds")
    rows, prs, volume, n_sets, milestones, reps_total = [], [], 0.0, 0, [], 0
    skill_rows, stretch_rows = [], []
    first_ever = not session_data.all_sets(username)
    for item in sess["items"]:
        done = _done_rows(item, unit)
        if not done:
            continue
        lift = item["lift"]
        if lift.get("phase"):  # warm-up or cool-down: logged as stretching, never a lift or a record
            for n, d in enumerate(done, 1):
                stretch_rows.append({"exercise": item["exercise"], "set_no": n, "weight": 0.0, "reps": d["reps"], "is_pr": False})
                n_sets += 1
                reps_total += 0 if lift.get("hold") else d["reps"]  # holds are seconds, not reps
            continue
        if lift.get("skill_part"):  # skill block: logged as skill practice, and the step counts toward moving up
            for n, d in enumerate(done, 1):
                skill_rows.append({"exercise": f"Skill: {item['exercise']}", "set_no": n, "weight": 0.0,
                                   "reps": d["reps"], "is_pr": False})
                n_sets += 1
                reps_total += 0 if lift.get("hold") else d["reps"]
            if lift.get("skill"):
                note = _count_skill_practice(username, lift["skill"], [d["reps"] for d in done])
                if note:
                    milestones.append(note)
            continue
        if lift.get("hold"):  # logged by time; never a "lift" to progress. A longer hold than ever is a record.
            best = _best_hold(item)
            top = max(d["reps"] for d in done)
            for n, d in enumerate(done, 1):
                is_pr = bool(best) and d["reps"] == top and top > best
                rows.append({"exercise": item["exercise"], "set_no": n, "weight": 0.0, "reps": d["reps"], "is_pr": is_pr})
                n_sets += 1
            if best and top > best:
                prs.append({"exercise": item["exercise"], "kind": "hold", "weight": 0, "reps": top, "before": best})
            continue
        flags, best = training.find_prs(item["prev"], done, lift.get("pr_weight"), lift.get("pr_reps"))
        for n, (d, kind) in enumerate(zip(done, flags), 1):
            rows.append({"exercise": item["exercise"], "set_no": n, "weight": d["weight"], "reps": d["reps"], "is_pr": bool(kind)})
            volume += d["weight"] * d["reps"]
            reps_total += d["reps"]
            n_sets += 1
        if best:
            before = max([s["weight"] for s in item["prev"]] + [lift.get("pr_weight") or 0])
            prs.append({**best, "exercise": item["exercise"], "before": before or None})
            if best["kind"] == "weight":
                label = training.milestone_crossed(before, best["weight"], unit)
                if label:
                    milestones.append(f"{item['exercise']}: {label}")
        top = max(done, key=lambda d: (d["weight"], d["reps"]))
        if lift.get("pr_weight") is None or top["weight"] > lift["pr_weight"] + training.EPS:  # keep the baseline current
            session_data.upsert_lift(
                username, item["exercise"], lift["day_type"], top["weight"], top["reps"],
                lift["rep_low"], lift["rep_high"], lift["sets"],
            )
    if rows:
        session_data.log_sets(username, sess["id"], performed_at, sess["day"], rows)
    if skill_rows:
        session_data.log_sets(username, uuid.uuid4().hex, performed_at, "skill", skill_rows)
    if stretch_rows:
        session_data.log_sets(username, uuid.uuid4().hex, performed_at, "stretch", stretch_rows)
    titles = dict(session_data.settings(username).get("session_titles") or {})  # what each workout was called
    titles[sess["id"]] = sess.get("source") or training.DAY_LABELS.get(sess["day"], "Workout")
    session_data.save_settings(username, last_source=sess.get("source"), session_titles=titles)
    feels = dict(session_data.settings(username).get("feels", {}))
    feels.update({i["exercise"]: i["feel"] for i in sess["items"] if i.get("feel") and _done_rows(i, unit)})
    if feels != session_data.settings(username).get("feels", {}):
        session_data.save_settings(username, feels=feels)
    minutes = int(sess.get("minutes_override") or 0) or training.plausible_minutes(_workout_seconds(sess) / 60, _session_minutes(sess))[0]
    week, _ = training.streak_summary(session_data.all_sets(username))
    # how special was today? quiet by default, expressive when earned
    tier = "big" if (first_ever or milestones or len(prs) >= 2) else "pr" if prs else "none"
    return {"names": [i["exercise"] for i in sess["items"] if _done_rows(i, unit)], "source": sess.get("source"),
            "from": sess.get("from"),
            "prs": prs, "sets": n_sets, "volume": volume, "reps": reps_total, "minutes": minutes, "unit": unit, "day": sess["day"],
            "tier": tier, "first_ever": first_ever, "milestones": milestones, "week": week,
            "next": training.suggest_split(sess["day"], any(l["day_type"] == "upper" for l in session_data.lifts(username)),
                                           any(l["day_type"] == "lower" for l in session_data.lifts(username)))}


@st.dialog("Workout complete", width="large")
def celebrate(username, summary, pages):
    unit, tier = summary["unit"], summary["tier"]

    cards = []
    for p in summary["prs"]:
        if p["kind"] == "hold":
            cards.append({"title": p["exercise"], "big": amount(0, p["reps"], unit, "hold"),
                          "badge": f"+{p['reps'] - p['before']} s", "note": f"Longest hold · was {p['before']} s"})
            continue
        up = p["kind"] == "weight" and p["before"]
        cards.append({
            "title": p["exercise"],
            "big": amount(p["weight"], p["reps"], unit),
            "badge": f"+{training.fmt_weight(p['weight'] - p['before'], unit)}" if up else None,
            "note": ("Heaviest ever" if p["kind"] == "weight" else "Most reps ever" if not p["weight"] else "Most reps at this weight")
                    + (f" · was {training.fmt_weight(p['before'], unit)}" if up else ""),
        })
    chips = list(summary["milestones"])
    if summary["first_ever"]:
        chips.insert(0, "Your first workout is in the books")
    if summary["week"] >= 1:
        chips.append(f"{summary['week']} workout{'s' if summary['week'] != 1 else ''} this week")
    n = len(summary["prs"])
    sub = (f"{n} new personal record{'s' if n != 1 else ''}" if n
           else "Every walk counts toward your week." if summary.get("day") == "cardio"
           else "Stretching adds up across the week. Nice work making time for it." if summary.get("day") == "stretch"
           else "Today's numbers are your baseline. Next time, you're aiming to beat them." if summary["first_ever"]
           else "No PR today, and that's fine. Showing up is what builds the next one.")
    st.html(celebration.render(tier, celebration.headline(tier), sub, cards, chips))
    import gifs
    if gifs.enabled(username):  # a little fun, G-rated (GIPHY); the flame above stays either way
        gifs.show(username, "pr" if summary["prs"] else "done", height=170)

    # Three numbers, never a zero: a stat that doesn't apply (no weights, under a minute) gives way to one that does.
    pool = [("Sets", summary["sets"]),
            ("Total lifted", f"{round(training.to_unit(summary['volume'], unit)):,} {unit}") if summary["volume"] else None,
            ("Reps", f"{summary.get('reps', 0):,}") if summary.get("reps") else None,
            ("Minutes", summary["minutes"]) if summary["minutes"] else None,
            ("Exercises", len(summary.get("names") or [])) if summary.get("names") else None,
            ("Records", len(summary["prs"])) if summary["prs"] else None] + list(summary.get("extra") or [])
    stats = [x for x in pool if x and x[1]][:3]
    st.html('<div style="display:flex;justify-content:space-between;gap:.5rem;margin:.4rem 0 .6rem;text-align:center">'
            + "".join(f'<div style="flex:1"><div style="font-size:1.6rem;font-weight:800;letter-spacing:-.02em">{v}</div>'
                      f'<div style="font-size:.78rem;opacity:.65">{k}</div></div>' for k, v in stats) + "</div>")
    if summary.get("day") == "cardio":
        st.caption("Walking minutes add up across the week. Your plan on Home shows what's next.")
    elif summary.get("day") == "stretch":
        st.caption("Stretch on at least 2 or 3 days a week; total time per week is what counts most.")
    elif summary.get("source"):  # a curated workout or saved routine: repeating it is the plan (2-3 days a week)
        st.caption(f"Next time: {summary['source']} again in 2 or 3 days, aiming for one more rep. "
                   "Or pick something new from Workout.")
    else:
        st.caption(f"Next time we'll suggest {training.DAY_LABELS[summary['next']].lower()}. "
                   "Rest a day before training the same muscles hard again.")

    if summary.get("names") and not summary.get("source"):
        done = st.session_state.get("cel_saved")
        if done:
            minis = prepare_minis([e for e in (find_exercise(n) for n in summary["names"]) if e])
            ui.saved(f"Saved as {done}", "It's in your playlists, ready to start next time.", [minis.get(n) for n in summary["names"]])
        else:
            name = st.text_input("Save this workout as a playlist (optional)", placeholder="e.g. My Monday upper", key="cel_rt")
            if st.button("Save playlist", icon=":material/bookmark_add:", key="cel_rt_save", disabled=not (name or "").strip()):
                for ex in summary["names"]:
                    session_data.add_routine(username, name.strip(), [ex], 3, 8, 0)
                st.session_state.update(cel_saved=name.strip(), t_summary=summary)  # keep this screen open
                st.rerun()
    a, b = st.columns(2)
    back = summary.get("from") if summary.get("from") in pages else "home"  # back to where you started it
    if a.button("Done", type="primary", width="stretch", key="cel_done"):
        ui.go(back)
    if b.button("See progress", width="stretch", key="cel_prog"):
        ui.go("progress")

"""Make a playlist from a video file or a link, in as few taps as possible.

    Your own video  -> pick the file -> "Find the moves" -> Save                (segmenter.py cuts it, no AI)
    A page of exercises (any public exercise-library page) -> paste -> "Find the moves" -> Save   (page_import.py)
    A single picture/GIF link -> same, one move
    YouTube / Pinterest / Instagram / Facebook / TikTok -> we explain, in one line, the quickest way (screen-record it):
        those sites do not allow apps to take their videos apart, so we never try.

The review screen is the same for all of them: every move is ticked, the person unticks what they don't want, can rename,
and (for videos) join two moves or split one. One "Save" makes the moves into the person's own exercises and puts them in a
new or existing playlist. The video is held in memory only while this page is open; it is written to a temp file for
a moment each time ffmpeg needs it and deleted straight away. Nothing is uploaded anywhere.

State lives in st.session_state["vi"] (a dict) plus widget keys starting "vi_"; _reset() clears both.
"""
import base64
import contextlib
import io
import re
import time
import uuid

import streamlit as st

import config
import exercise_data as ed
import link_meta
import page_import
import segmenter
import session_data
import tagger
import yt_marker
import ui
import video_links

VIDEO_TYPES = ["mp4", "mov", "m4v", "webm"]
TIMED_SECONDS = 30   # a held move in a playlist that counts reps starts at 30 seconds (the person can change it any time)
# What to say for links whose video we can't take apart. One plain sentence plus the quick way out.
_SOCIAL = {
    "youtube": "YouTube doesn't let apps cut up its videos.",
    "pinterest": "Pinterest doesn't let apps take its videos.",
    "instagram": "Instagram doesn't let apps take its videos.",
    "facebook": "Facebook doesn't let apps take its videos.",
    "tiktok": "TikTok doesn't let apps take its videos.",
}
_QUICK_WAY = "Screen-record it on your phone, then pick that recording here. It takes about a minute."


# --- state ---------------------------------------------------------------------------------------------
def _s():
    return st.session_state.setdefault("vi", {})


def _reset():
    """Forget the video, the moves and every widget this page made (and delete the copy the player was reading)."""
    _drop_file((st.session_state.get("vi") or {}).get("file"))
    st.session_state.pop("vi", None)
    for k in [k for k in st.session_state if str(k).startswith("vi_")]:
        del st.session_state[k]


UPLOADS = config.BASE_DIR / "static" / "uploads"
URL_PREFIX = "/app/static/uploads/"


def _publish_file(s):
    """Put the picked video where the page's own player can read it (the app serves ./static to this browser), under a long
    random name, and return its address. It lives only while the person is marking moves: _reset() deletes it, and any copy
    left behind by a closed tab is swept after a day. Never shown or linked anywhere else."""
    if s.get("file"):
        return URL_PREFIX + s["file"]
    UPLOADS.mkdir(parents=True, exist_ok=True)
    cutoff = time.time() - 86400
    for old in UPLOADS.glob("*.mp4"):
        try:
            if old.stat().st_mtime < cutoff:
                old.unlink()
        except OSError:
            pass
    name = uuid.uuid4().hex + ".mp4"
    (UPLOADS / name).write_bytes(s["data"])
    s["file"] = name
    return URL_PREFIX + name


def _drop_file(name):
    if name and re.fullmatch(r"[0-9a-f]{32}\.mp4", name):      # only ever a name we made: never a path from anywhere else
        try:
            (UPLOADS / name).unlink()
        except OSError:
            pass


def _mark_on_video(s):
    """Your own video, marked by hand: the video stays on top, Start/End (or typed times) say where each move is, and each
    marked part becomes a move with a looping preview. Works for a video of any length: nothing is limited to a first stretch."""
    st.caption("Play your video (speed it up to skip the talking). Mark where each move starts and ends, or type the times. "
               "Only those parts are kept. Names, reps and tags come next.")
    marks = yt_marker.marker(src=_publish_file(s), key="vi_marker_file", marks=s.get("marks", []))
    if marks != s.get("marks", []):
        s["marks"] = marks
        full = s.get("full") or s["length"]
        segs = [(float(m["start"]), float(min(m["end"], full))) for m in marks if m["start"] < full]
        new = [g for g in segs if g not in s["clips"]]
        if new:
            with st.status("Making a preview of each move...", expanded=True) as status:
                bar = st.progress(0.0, text="Getting ready")
                with _temp(s["data"]) as path:
                    s["clips"].update(_cut_clips(path, new, bar, 0.0, 1.0, "Preview", maxlen=15))
                status.update(label="Done", state="complete")
        s["moves"] = [{"id": f"k{a:.0f}_{b:.0f}", "seg": (a, b), "name": f"Move {segmenter.stamp(a)}"} for a, b in segs]
        s["exact"] = True
        st.rerun()


def _video_mode_box(s):
    """Automatic cuts, or mark them yourself. A long video starts on 'mark them' (the automatic look only covers 3 minutes).
    Each way keeps its own list, so switching back and forth loses nothing."""
    long = (s.get("full") or 0) > segmenter.MAX_SECONDS + 1
    mode = st.segmented_control("How to split it", ["Automatic cuts", "I'll mark them"],
                                default="I'll mark them" if long else "Automatic cuts", key="vi_mode") or "Automatic cuts"
    if mode == "I'll mark them":
        if s.get("view") != "mark":
            s["auto_moves"], s["auto_exact"], s["view"] = s["moves"], s.get("exact", False), "mark"
            s["moves"], s["exact"] = s.get("mark_moves", []), True
        _mark_on_video(s)
        s["mark_moves"] = s["moves"]
        return True
    if s.get("view") == "mark":
        s["mark_moves"], s["view"] = s["moves"], "auto"
        s["moves"], s["exact"] = s.get("auto_moves", s["moves"]), s.pop("auto_exact", False)
    return False


@contextlib.contextmanager
def _temp(data):
    """The video as a temp file for the length of the block, deleted afterwards (even on an error)."""
    path = segmenter.save_temp(data)
    try:
        yield path
    finally:
        segmenter.discard(path)


def _data_url(gif):
    return "data:image/gif;base64," + base64.b64encode(gif).decode()


def _back():
    _reset()
    st.session_state.pop("lib_view", None)
    st.session_state["lib_tab_next"] = "Playlists"


# --- page ----------------------------------------------------------------------------------------------
def page(username, pages):
    s = _s()
    st.button("Playlists", icon=":material/arrow_back:", key="vi_back", on_click=_back)
    st.title("Make a playlist from a video", anchor=False)
    if s.get("moves") or s.get("kind") in ("link", "video"):    # a video with no moves marked yet still shows its player
        _review(username, s)
    else:
        _start(s)


def _start(s):
    """Step 1: give us a video file or a link. One button."""
    st.caption("Pick a workout video from your phone, or paste a link to a page full of exercises. "
               "We split it into single moves for you. You can change anything before saving.")
    up = st.file_uploader("Your video", type=VIDEO_TYPES, key=f"vi_file{s.get('n', 0)}",
                          help="Up to 100 MB (about 10 to 20 minutes of phone video). For a longer one, paste its YouTube link instead. The video stays on this device and is never uploaded anywhere else.")
    link = st.text_input("Or paste a link", key="vi_link", placeholder="https://...", max_chars=500)
    if s.get("err"):
        st.error(s["err"])
    if s.get("tip"):
        st.info(s["tip"])
    if st.button("Find the moves", type="primary", key="vi_go", width="stretch", icon=":material/search:",
                 disabled=not (up or link.strip())):
        s["err"], s["tip"] = "", ""
        _find(s, up, link)
        st.rerun()


def _find(s, up, link):
    """Turn the file or link into s['moves'] (or an err / tip message)."""
    if up is not None:
        _find_video(s, up)
        return
    k = video_links.classify(link)
    if k.kind == "rejected":
        s["err"] = k.reason
    elif video_links.unsupported_message(k.kind):
        s["err"] = video_links.unsupported_message(k.kind)      # Pinterest / Instagram / ...: say no, and say what works
    elif k.kind in _SOCIAL:
        _find_link(s, k)
    elif k.kind == "image":
        _find_page(s, [{"url": k.url, "name": ed_name_from_url(k.url)}], k.url)
    else:
        with st.status("Reading the page...", expanded=True) as status:
            try:
                moves = page_import.find_moves(k.url)
            except ValueError as e:
                status.update(label="Couldn't read that page", state="error")
                s["err"] = str(e)
                return
            status.update(label=f"Found {len(moves)} exercises", state="complete")
        _find_page(s, moves, k.url)


def _find_link(s, k):
    """A YouTube/Pinterest/Instagram/Facebook/TikTok link. We can't take their video apart, so the move keeps the link and
    plays it in that site's own player; for YouTube the person says which part is the workout (skipping the talking)."""
    with st.status("Reading the link...", expanded=True) as status:
        try:
            url = link_meta.resolve(k.url)
        except ValueError as e:
            status.update(label="Couldn't open that link", state="error")
            s["err"] = str(e)
            return
        info = link_meta.meta(url)
        status.update(label=info["title"] or "Found it", state="complete")
    s.update(kind="link", link=info, source=info["url"], more=0, last_marker=[])
    s["moves"] = [] if info["kind"] == "youtube" else [{"id": "l0", "name": _short(info["title"]) or _SITE.get(info["kind"], "My move"), "start": 0, "end": 0,
                   "hint": info["title"]}]


def _short(title, limit=50):
    """A title cut at a word boundary to fit a name (no 'Full Routin')."""
    return title if len(title) <= limit else title[:limit].rsplit(" ", 1)[0].rstrip(" -|,:(")


_SITE = {"youtube": "YouTube move", "pinterest": "Pinterest move", "instagram": "Instagram move",
         "facebook": "Facebook move", "tiktok": "TikTok move"}


def _default_name(s, start, i):
    """A name for a part the person did not name: the video's own title plus where it starts ('Exercises to elevate your 0:10').
    Unlike 'Move 1' it says what it is, and two imports never collide."""
    base = _short(s["link"]["title"], 30) if s.get("link") else ""
    return f"{base} {segmenter.stamp(start)}".strip() if base else f"Move {i + 1}"


def _timestamp_box(s):
    """Paste exact times (or, on YouTube, the description's chapter list) and every part becomes its own move."""
    with st.expander("Type where each move is"):
        # Short and concrete: one line per move is all there is to learn. The long forms (chapter list, transcript) are
        # still understood; they are mentioned once, at the end, for people who have them.
        st.caption("One move per line: when it starts, when it ends, then its name.")
        st.button("Show me an example", key="vi_stamps_ex", type="tertiary", icon=":material/lightbulb:",
                  on_click=lambda: st.session_state.update(vi_stamps="0:06 - 0:09 Squat\n0:10 - 0:14 Lunge"))
        txt = st.text_area("Timestamps", key="vi_stamps", height=110, label_visibility="collapsed",
                           placeholder="0:06 - 0:09 Squat\n0:10 - 0:14 Lunge")
        st.caption("Have the video's chapter list or transcript? Paste that instead.")
        if st.button("Use these", key="vi_stamps_go"):
            if link_meta.looks_like_transcript(txt):    # a pasted transcript: find where each exercise is named
                wins = link_meta.from_transcript(txt, [e["name"] for e in ed.load_exercises()])
                if not wins:
                    st.warning("I read that as a transcript but heard no exercise names in it. Add the times yourself, "
                               "one per line, like 4:33 - 4:35 Squat.")
                    return
                st.session_state["vi_tr_note"] = f"Found {len(wins)} exercise{'s' if len(wins) != 1 else ''} named in the transcript. Each starts where it was first said: check the times."
            else:
                st.session_state.pop("vi_tr_note", None)
                wins = link_meta.ranges(txt) or link_meta.windows(link_meta.timestamps(txt))   # exact ranges win over chapters
            if wins:
                # new ids every time: Streamlit remembers each box by its key, so reusing "l0" would bring back the old move's
                # name and times in the first card
                s["gen"] = s.get("gen", 0) + 1
                s["moves"] = [{"id": f"r{s['gen']}_{i}", "name": lab or _default_name(s, a, i), "start": a, "end": b, "hint": lab}
                              for i, (a, b, lab) in enumerate(wins[:segmenter.MAX_MOVES])]
                st.rerun()
            else:
                st.warning("I couldn't find times in that. Each line needs one, like 1:30 Squat.")


def _video_times_box(s):
    """Own video / screen recording: paste where each move starts and stops (on this recording's clock) and each part is cut
    out exactly and repeats on its own. The fix for sites that will not loop a section (Instagram, Pinterest...)."""
    with st.expander("Type where each move is", expanded=bool(s.get("exact"))):
        st.caption("One move per line: when it starts, when it ends, then its name. Only those parts are kept, and each repeats by itself.")
        st.button("Show me an example", key="vi_vtimes_ex", type="tertiary", icon=":material/lightbulb:",
                  on_click=lambda: st.session_state.update(vi_vtimes="0:06 - 0:09 Squat\n0:10 - 0:14 Lunge"))
        txt = st.text_area("Times", key="vi_vtimes", height=110, label_visibility="collapsed",
                           placeholder="0:06 - 0:09 Squat\n0:10 - 0:14 Lunge")
        a, b = st.columns(2)
        if a.button("Cut these", key="vi_vtimes_go", width="stretch"):
            full = s.get("full") or s["length"]      # anywhere in the whole video, not only the part that was looked at
            wins = [(x, min(y, full), lab) for x, y, lab in link_meta.ranges(txt) if x < full]
            if not wins:
                st.warning("I couldn't find parts inside this video. Each line needs two times, like 0:06 - 0:09.")
            else:
                with st.status("Cutting each part...", expanded=True) as status:
                    s["gen"] = s.get("gen", 0) + 1
                    use = [(float(x), float(y), lab) for x, y, lab in wins[:segmenter.MAX_MOVES]]
                    bar = st.progress(0.0, text="Getting ready")
                    with _temp(s["data"]) as path:
                        got = _cut_clips(path, [(x, y) for x, y, _ in use], bar, 0.0, 1.0, "Cutting part", maxlen=15)
                    s["clips"].update(got)
                    moves = [{"id": f"x{s['gen']}_{i}", "seg": (x, y), "name": lab or f"Move {segmenter.stamp(x)}"}
                             for i, (x, y, lab) in enumerate(use)]
                    bar.progress(1.0, text="All done")
                    status.update(label=f"Cut {len(moves)} parts", state="complete")
                s["moves"], s["exact"] = moves, True
                st.rerun()
        if s.get("exact"):
            b.button("Use automatic cuts", key="vi_vtimes_auto", width="stretch", on_click=_video_moves, args=(s,))


def _marks_to_moves(s, marks):
    """The taps from the player become the moves (named Move 1, Move 2... until the person renames them)."""
    s["moves"] = [{"id": f"m{x['start']}_{x['end']}", "name": _default_name(s, x["start"], i), "start": x["start"], "end": x["end"], "hint": ""}
                  for i, x in enumerate(marks)]


def _watch_and_tap(s):
    """YouTube: the person plays the video at their own speed and taps where each workout move starts and ends. Every tap
    pair becomes a move that will play only that part, silently, on a loop. Nothing else of the video is kept."""
    st.caption("Play the video (speed it up to skip the talking). Mark where each move starts and ends, or type the times. "
               "Only those parts are kept, each as a short silent loop.")
    marks = yt_marker.marker(video_id=video_links.classify(s["link"]["url"]).video_id, key="vi_marker")
    if marks != s.get("last_marker"):   # the person tapped something: rebuild the move list from the taps
        s["last_marker"] = marks
        _marks_to_moves(s, marks)
        st.rerun()


def _link_card(m, s):
    """One link move: its looping part (YouTube), its start and end to fine-tune, or the picture and a note (other sites)."""
    info = s["link"]
    if info["kind"] == "youtube":
        ui.link_demo({"link": {"kind": "youtube", "url": info["url"], "start": m["start"], "end": m["end"]}}, height=170)
        a, b = st.columns(2)
        a.text_input("Starts at", value=segmenter.stamp(m["start"]), key=f"vi_st_{m['id']}", help="Like 1:30")
        b.text_input("Ends at", value=segmenter.stamp(m["end"]) if m["end"] else "", key=f"vi_en_{m['id']}",
                     placeholder="end of video", help="Like 2:10. Leave empty to play to the end.")
    else:
        if info["thumb"]:
            ui.demo(info["thumb"], max_h="26vh")
        a, b = st.columns(2)
        a.text_input("Starts at", value=segmenter.stamp(m["start"]) if m["start"] else "", key=f"vi_st_{m['id']}",
                     placeholder="optional", help="Where this move is in the video, like 0:10. A note for you: "
                     f"{info['kind'].title()}'s player can't jump to it.")
        b.text_input("Ends at", value=segmenter.stamp(m["end"]) if m["end"] else "", key=f"vi_en_{m['id']}", placeholder="optional",
                     help="Like 0:14")
        st.caption(f"{info['kind'].title()} plays the whole video. Your workout shows where each move is. "
                   "Want only that part to repeat? Screen-record the video, then pick the recording at the top and paste these same times: "
                   "each part is cut out and loops by itself.")


def _link_times(m):
    """(start, end) seconds typed for a link move; unreadable or backwards times fall back to the whole video."""
    a = link_meta.seconds(st.session_state.get(f"vi_st_{m['id']}", "")) or 0
    b = link_meta.seconds(st.session_state.get(f"vi_en_{m['id']}", "")) or 0
    return (a, b) if b > a else (a, 0)


def ed_name_from_url(url):
    """'.../incline_row.gif?x=1' -> 'Incline row' (or 'My move' when the name says nothing)."""
    import bulk_add
    from urllib.parse import urlparse
    return bulk_add.guess_name(urlparse(url).path.rsplit("/", 1)[-1]) or "My move"


def _find_page(s, moves, source):
    s["kind"], s["source"] = "page", source
    s["more"] = max(0, len(moves) - page_import.MAX_MOVES)   # a long page: the first MAX_MOVES, and we say so
    moves = moves[:page_import.MAX_MOVES]
    s["moves"] = [{"id": f"p{i}", "name": m["name"], "url": m["url"], "hint": m.get("hint", "")} for i, m in enumerate(moves)]


def _cut_clips(path, segs, bar, start, span, label, maxlen=None):
    """Make a small looping preview for each (start, end) part, moving the bar from `start` by `span` as each one finishes.
    Shows 'preview 3 of 8' and a rough time left (from the average so far) once two are done. Returns {part: gif bytes}."""
    out, t0, n = {}, time.time(), max(len(segs), 1)
    for k, g in enumerate(segs):
        left = ""
        if k >= 2:
            secs = round((time.time() - t0) / k * (n - k))
            left = f" (about {secs} s left)" if secs >= 5 else ""
        bar.progress(min(start + span * k / n, 1.0), text=f"{label} {k + 1} of {n}{left}")
        out[g] = segmenter.clip_gif(path, *g, maxlen=maxlen)
    return out


def _find_video(s, up):
    """Read the video, find the cuts, make a preview for each move: with a story the person can follow."""
    if not segmenter.available():
        s["err"] = "Cutting videos isn't set up on this copy of the app yet. Pictures and links still work."
        return
    data = up.getvalue()
    if not segmenter.sniff(data[:16]):
        s["err"] = "That doesn't look like a video file. Try an MP4 or MOV."
        return
    _scan(s, data, 0.0)


def _scan(s, data, offset):
    """Look for the moves in MAX_SECONDS of the video starting at `offset` seconds (0 for the first look). A long video is
    never cut off for good: the automatic look covers one stretch, and the person can look at any other stretch, or type
    exact times anywhere in the whole video. Times are always the video's own clock (s['base'] = where this look began)."""
    with st.status("Opening your video...", expanded=True) as status:
        # One bar for the whole job. Opening and watching are single steps we cannot measure, so they get a fixed share
        # and a plain name; the previews (the slow part) move the bar one move at a time.
        bar = st.progress(0.0, text="Step 1 of 3: opening your video")
        with _temp(data) as path:
            full = segmenter.duration(path)
            if full < 1.5:
                status.update(label="Couldn't read that video", state="error")
                s["err"] = "That video couldn't be read, or it is too short. Try another one."
                return
            if offset >= full - 1.5:
                status.update(label="That's past the end of the video", state="error")
                s["err"] = f"The video is only {segmenter.stamp(full)} long. Pick an earlier time."
                return
            bar.progress(0.1, text="Step 2 of 3: watching for where one move ends and the next begins")
            frames = segmenter.load_frames(path, offset)
            cuts = segmenter.detect(frames)
            window = min(full - offset, segmenter.MAX_SECONDS)
            segs = [(a + offset, b + offset) for a, b in segmenter.segments(cuts, window)]
            clips = _cut_clips(path, segs, bar, 0.5, 0.5, f"Found {len(segs)} move{'s' if len(segs) != 1 else ''}. Step 3 of 3: preview")
        bar.progress(1.0, text="All done")
        status.update(label="Done", state="complete")
    s.update(kind="video", data=data, length=window, base=offset, full=full, cuts=cuts, clips=clips)
    s["gen"] = s.get("gen", 0) + 1     # new move ids: the old cards' names and ticks belong to the old look
    _video_moves(s)


def _video_moves(s):
    """Rebuild the move list from the current cuts. Previews already made are reused; new ones are cut on demand."""
    s["exact"] = False
    base = s.get("base", 0.0)
    segs = [(a + base, b + base) for a, b in segmenter.segments(s["cuts"], s["length"])]
    missing = [g for g in segs if g not in s["clips"]]
    if missing:
        with _temp(s["data"]) as path:
            for g in missing:
                s["clips"][g] = segmenter.clip_gif(path, *g)
    s["moves"] = [{"id": f"v{g[0]:.2f}", "seg": g, "name": f"Move {segmenter.stamp(g[0])}"} for g in segs]


def _scan_box(s):
    """A video longer than the automatic look (3 minutes): say which stretch was looked at, and let the person look at another."""
    full, base, window = s.get("full", 0), s.get("base", 0.0), s.get("length", 0)
    if full <= segmenter.MAX_SECONDS + 1:
        return
    st.caption(f"Your video is {segmenter.stamp(full)} long. The automatic cuts looked at {segmenter.stamp(base)} to "
               f"{segmenter.stamp(base + window)}. Want moves from another part?")
    with st.container(key="keep-scan"):
        a, b = st.columns([3, 2], vertical_alignment="bottom")
        at = a.text_input("Look from (like 12:30)", key="vi_scan_at", placeholder=segmenter.stamp(min(base + window, full - 5)))
        if b.button("Find moves", key="vi_scan_go", width="stretch"):
            sec = link_meta.seconds(at) if at.strip() else base + window
            if sec is None or sec < 0:
                st.warning("Type a time like 12:30.")
            else:
                _scan(s, s["data"], float(sec))
                st.rerun()


# --- step 2: review and save ---------------------------------------------------------------------------
def _edit_cuts(s, op, i):
    """Join move i with the next one, or split it in two; then rebuild the list."""
    s["cuts"] = segmenter.join(s["cuts"], i) if op == "join" else segmenter.split(s["cuts"], s["length"], i)
    _video_moves(s)


def _review(username, s):
    moves, video, link = s["moves"], s["kind"] == "video", s["kind"] == "link"
    if video:
        if not _video_mode_box(s):          # marking by hand replaces the automatic tools below
            _scan_box(s)
            _video_times_box(s)
        moves = s["moves"]
        if not moves:
            st.info("Your moves will show up here as you mark them.")
            return
    if link and s["link"]["kind"] != "youtube":
        _timestamp_box(s)   # a short reel full of moves: paste where each one is, get one move per part
    if link and s["link"]["kind"] == "youtube":
        _watch_and_tap(s)
        _timestamp_box(s)
        if not moves:   # nothing tapped yet: say what happens next, and offer the whole video as one move
            st.info("Your moves will show up here as you tap them.")
            if st.button("It's all workout: use the whole video", key="vi_whole", width="stretch"):
                s["moves"] = [{"id": "l0", "name": _short(s["link"]["title"]) or "YouTube move", "start": 0, "end": 0, "hint": s["link"]["title"]}]
                st.rerun()
            return
    st.markdown(f"**{len(moves)} move{'s' if len(moves) != 1 else ''} found**")
    if s.get("more"):
        st.caption(f"This page has {s['more']} more. Save these first, then paste the link again for the rest.")
    st.caption("All of them are ticked. Untick any you don't want, or rename them."
               + (" Two moves that are really one? Tap Join. One that is really two? Tap Split." if video and not s.get("exact") else ""))
    for i, m in enumerate(moves):
        with st.container(border=True):
            if video:
                gif = s["clips"].get(m["seg"])
                ui.demo(_data_url(gif) if gif else None, max_h="26vh")
                st.caption(f"{segmenter.stamp(m['seg'][0])} to {segmenter.stamp(m['seg'][1])}")
            elif link:
                _link_card(m, s)
            else:
                ui.demo(m["url"], max_h="26vh")
            st.text_input("Name", value=m["name"], key=f"vi_nm_{m['id']}", max_chars=50, label_visibility="collapsed")
            st.checkbox("Include", value=True, key=f"vi_in_{m['id']}")
            _tag_editor(m, s)
            if video and not s.get("exact"):
                with ui.pair(f"vi-cut{i}") as (a, b):
                    last = i == len(moves) - 1
                    a.button("Join with next", key=f"vi_j{m['id']}", width="stretch", icon=":material/merge:", disabled=last,
                             on_click=_edit_cuts, args=(s, "join", i))
                    b.button("Split in two", key=f"vi_s{m['id']}", width="stretch", icon=":material/call_split:",
                             disabled=m["seg"][1] - m["seg"][0] < 2.0 or len(moves) >= segmenter.MAX_MOVES,
                             on_click=_edit_cuts, args=(s, "split", i))
    chosen = [m for m in moves if st.session_state.get(f"vi_in_{m['id']}", True)]
    st.markdown("**Where to save**")
    existing = session_data.routines(username)
    to = st.selectbox("Save to", ["A new playlist"] + existing, key="vi_to", label_visibility="collapsed")
    name = ""
    if to == "A new playlist":
        name = st.text_input("Playlist name", value=_free_name(username), key="vi_plname", max_chars=40, placeholder="e.g. Quick abs")
    c1, c2, c3 = st.columns([2, 1, 1])
    kind = c1.segmented_control("Counted in", ["Reps", "Seconds"], default="Reps", key="vi_kind")
    sets = c2.number_input("Sets", 1, 10, 3, key="vi_sets")
    each = c3.number_input("Seconds each" if kind == "Seconds" else "Reps", 1, 300, 30 if kind == "Seconds" else 10,
                           key=f"vi_each_{kind}")
    if kind != "Seconds" and any(tagger.is_hold(st.session_state.get(f"vi_nm_{m['id']}") or m["name"]) for m in chosen):
        st.caption(f"Held moves (like a plank hold) count in seconds automatically: {TIMED_SECONDS} each to start.")
    if s.get("err"):
        st.error(s["err"])
    if st.button(f"Save {len(chosen)} move{'s' if len(chosen) != 1 else ''}", type="primary", key="vi_save",
                 width="stretch", icon=":material/check:", disabled=not chosen):
        _save(username, s, chosen, to, name, kind == "Seconds", int(sets), int(each))
    if st.button("Start over", key="vi_over", width="stretch"):
        _reset()
        st.rerun()


def _free_name(username):
    """A playlist name that is already free, so Save never waits on typing: 'Video workout', 'Video workout 2'..."""
    taken, out, n = set(session_data.routines(username)), "Video workout", 2
    while out in taken:
        out, n = f"Video workout {n}", n + 1
    return out


def _tag_editor(m, s):
    """Tags for one move, in the app's own words. They are filled in for you (see tagger.py) and shown in one line;
    "Tags" opens the three things you can change: main muscle, equipment, and your own tags."""
    t = tagger.tag(st.session_state.get(f"vi_nm_{m['id']}") or m["name"], m.get("hint", ""), ed.load_exercises())
    muscles = sorted(tagger.REGION_OF)
    equip = sorted({e.get("equipment") for e in ed.load_exercises() if e.get("equipment")} | {"body only"})
    with st.expander(f"Tags: {t['muscle'] or 'pick a muscle'}, {t['equipment']}"):
        why_muscle, why_equip = tagger.why(t)
        st.caption(f"{why_muscle} {why_equip} Change anything that's wrong.")
        # a fresh default only until the person touches it (the widget key holds their choice from then on)
        st.selectbox("Main muscle", muscles, index=muscles.index(t["muscle"]) if t["muscle"] else None,
                     key=f"vi_mu_{m['id']}", placeholder="Pick one")
        st.selectbox("Equipment", equip, index=equip.index(t["equipment"]) if t["equipment"] in equip else 0,
                     key=f"vi_eq_{m['id']}")
        st.multiselect("Your own tags", sorted(set(ed.all_tags()) | set(s.get("tags", []))), key=f"vi_tg_{m['id']}",
                       accept_new_options=True, max_selections=8, placeholder="e.g. warm-up, home, quick")
        if len(s.get("moves", [])) > 1:   # one choice for the whole video: no need to repeat it on every move
            st.button("Use these for every move", key=f"vi_all_{m['id']}", icon=":material/done_all:", type="tertiary",
                      on_click=_tags_to_all, args=(s, m, t))


def _tags_to_all(s, m, t):
    """Copy this move's muscle, equipment and own tags onto every other move (a button callback, so the other cards show
    the new values on the next run). A muscle that was never picked is not copied, so nothing gets blanked."""
    ss = st.session_state
    mu = ss.get(f"vi_mu_{m['id']}", t["muscle"] or None)
    eq = ss.get(f"vi_eq_{m['id']}", t["equipment"])
    tg = list(ss.get(f"vi_tg_{m['id']}") or [])
    for o in s.get("moves", []):
        if o["id"] == m["id"]:
            continue
        if mu:
            ss[f"vi_mu_{o['id']}"] = mu
        ss[f"vi_eq_{o['id']}"] = eq
        ss[f"vi_tg_{o['id']}"] = tg
    st.toast("Applied to every move", icon=":material/check_circle:")


def _unique(name, taken):
    """name, or 'name 2', 'name 3'... so it matches nothing in the library, your own exercises, or this batch."""
    n, out = 2, name
    while ed.find_exercise(out) or out in taken:
        out, n = f"{name} {n}", n + 1
    return out


def _picture(s, m):
    """The bytes for one move: its video clip, or the picture fetched from the page. b'' when it can't be had."""
    if s["kind"] == "video":
        return s["clips"].get(m["seg"], b"")
    try:
        return page_import.fetch_picture(m["url"] if s["kind"] == "page" else s["link"]["thumb"])
    except ValueError:
        return b""


def _source_tag(s):
    """An automatic tag that says where a move came from, so 'Your tags' can filter by source later."""
    if s["kind"] == "video":
        return "From video"
    if s["kind"] == "link":
        return s["link"]["kind"].title()
    from urllib.parse import urlparse
    return (urlparse(s.get("source", "")).hostname or "web").removeprefix("www.")


def _make_move(s, m, name, lib, hold):
    """THE one place an imported move becomes an exercise record (via ed.make_custom, the shared template), whatever the
    source: its picture/clip (a link move may have none), library tags filled in by tagger.py plus the person's edits,
    an automatic source tag, and for link moves the player link. Returns None when it can't be made."""
    pic = _picture(s, m)
    if not pic and s["kind"] != "link":
        return None
    link = None
    if s["kind"] == "link":
        start, end = _link_times(m)
        link = {"kind": s["link"]["kind"], "url": s["link"]["url"], "start": start, "end": end}
    kw = st.session_state
    guess = tagger.tag(name, m.get("hint", ""), lib)
    tags = list(kw.get(f"vi_tg_{m['id']}") or []) + [_source_tag(s)]
    source = {"video": "your own video", "page": s.get("source", ""), "link": s.get("source", "")}[s["kind"]]
    try:
        return ed.make_custom(name, kw.get(f"vi_mu_{m['id']}") or guess["muscle"] or None,
                              kw.get(f"vi_eq_{m['id']}") or guess["equipment"], hold, "", [io.BytesIO(pic)] if pic else [],
                              tags=tags, source=source, link=link)
    except (ValueError, OSError):
        return None


def _save(username, s, chosen, to, plname, hold, sets, each):
    """Make each ticked move one of the person's own exercises, then put them in the playlist. Reports what it skipped."""
    plname = plname.strip()
    if to == "A new playlist":
        if not plname:
            s["err"] = "Give the playlist a name."
            return
        if plname in session_data.routines(username):
            s["err"] = f"You already have a playlist called {plname}. Pick it from the list above, or use another name."
            return
    else:
        plname = to
    s["err"] = ""
    items, names, skipped, amounts = [e for e in ed.custom_list()], [], 0, {}
    lib = ed.load_exercises()
    bar = st.progress(0.0, text="Saving your moves...")
    for k, m in enumerate(chosen):
        bar.progress(k / len(chosen), text=f"Saving {k + 1} of {len(chosen)}...")
        base = (st.session_state.get(f"vi_nm_{m['id']}") or m["name"]).strip() or "My move"
        timed = hold or tagger.is_hold(base)    # a plank hold counts in seconds even if the playlist counts reps
        ex = _make_move(s, m, _unique(base, {x["name"] for x in items}), lib, timed)
        if ex is None:
            skipped += 1
            continue
        items.append(ex)
        names.append(ex["name"])
        amounts[ex["name"]] = each if (hold or not timed) else TIMED_SECONDS
    bar.empty()
    if not names:
        s["err"] = "None of those moves could be saved (the pictures were too big or couldn't be read)."
        return
    session_data.save_settings(username, custom_exercises=items)
    ed.set_custom(items)
    st.session_state.pop("_custom_media", None)
    for n in names:
        session_data.add_routine(username, plname, [n], sets, amounts.get(n, each), 0)
    _reset()
    st.session_state["lib_view"] = ("pl", plname)
    # Same "Start it now" pop-up the playlist builder shows: one tap from import to the workout.
    st.session_state["pl_made"] = ("Playlist ready" if to == "A new playlist" else "Moves added", plname, [])
    note =f" ({skipped} couldn't be saved)" if skipped else ""
    st.toast(f"Saved {len(names)} move{'s' if len(names) != 1 else ''} to {ui.md_escape(plname)}{note}",
             icon=":material/check_circle:")
    st.rerun()

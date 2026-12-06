"""Playlist folders: pure logic, no Streamlit, so it is easy to test.

State is one small dict, saved as JSON in the person's preferences (see session_data.folder_state):
    {"folders": [{"id": "f1a2b3c4", "name": "ABS"}], "assign": {"<playlist name>": "<folder id>"}}
A playlist is in at most one folder. Deleting a folder never deletes its playlists: they go back to "No folder".
Names are plain text: control characters are dropped, length is capped, and they are only ever shown escaped.
"""
import re
import uuid

MAX_FOLDERS = 20
MAX_NAME = 30
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def empty():
    return {"folders": [], "assign": {}}


def clean_name(name):
    """The name as it will be saved: no control characters, single spaces, at most MAX_NAME letters."""
    return re.sub(r"\s+", " ", _CONTROL.sub(" ", str(name or ""))).strip()[:MAX_NAME]


def normalize(state):
    """Whatever was saved (possibly damaged or hand-edited) as a safe state dict."""
    out = empty()
    if not isinstance(state, dict):
        return out
    seen = set()
    for f in state.get("folders") or []:
        if isinstance(f, dict) and isinstance(f.get("id"), str) and f["id"] not in seen:
            name = clean_name(f.get("name"))
            if name:
                seen.add(f["id"])
                out["folders"].append({"id": f["id"], "name": name})
    for pl, fid in (state.get("assign") or {}).items():
        if isinstance(pl, str) and fid in seen:
            out["assign"][pl] = fid
    return out


def problem(state, name, ignore_id=None):
    """Why this name can't be used, or '' if it can."""
    clean = clean_name(name)
    if not clean:
        return "Give the folder a name."
    if any(f["name"].lower() == clean.lower() for f in state["folders"] if f["id"] != ignore_id):
        return f"You already have a folder called {clean}."
    if ignore_id is None and len(state["folders"]) >= MAX_FOLDERS:
        return f"You can have up to {MAX_FOLDERS} folders. Remove one first."
    return ""


def create(state, name):
    """Returns (new state, folder id, problem). On a problem the state is unchanged and the id is None."""
    err = problem(state, name)
    if err:
        return state, None, err
    fid = uuid.uuid4().hex[:8]
    return {**state, "folders": state["folders"] + [{"id": fid, "name": clean_name(name)}]}, fid, ""


def rename(state, fid, name):
    err = problem(state, name, ignore_id=fid)
    if err or not any(f["id"] == fid for f in state["folders"]):
        return state, err or "That folder isn't there any more."
    folders = [{**f, "name": clean_name(name)} if f["id"] == fid else f for f in state["folders"]]
    return {**state, "folders": folders}, ""


def delete(state, fid):
    """Remove the folder; its playlists stay, just unfiled."""
    return {"folders": [f for f in state["folders"] if f["id"] != fid],
            "assign": {p: i for p, i in state["assign"].items() if i != fid}}


def assign(state, playlist, fid):
    """Put a playlist in a folder, or take it out when fid is None. Unknown folder ids are ignored."""
    a = dict(state["assign"])
    if fid is None:
        a.pop(playlist, None)
    elif any(f["id"] == fid for f in state["folders"]):
        a[playlist] = fid
    return {**state, "assign": a}


def rename_playlist(state, old, new):
    """A playlist that was renamed keeps its folder."""
    if old == new or old not in state["assign"]:
        return state
    a = dict(state["assign"])
    a[new] = a.pop(old)
    return {**state, "assign": a}


def folder_of(state, playlist):
    """The folder dict a playlist is in, or None."""
    fid = state["assign"].get(playlist)
    return next((f for f in state["folders"] if f["id"] == fid), None)


def playlists_in(state, fid, all_playlists):
    """Playlists in a folder, in the order of all_playlists. Names that no longer exist are ignored."""
    return [p for p in all_playlists if state["assign"].get(p) == fid]


def unfiled(state, all_playlists):
    return [p for p in all_playlists if p not in state["assign"]]

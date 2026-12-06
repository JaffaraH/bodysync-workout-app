"""Playlist folders: names, limits, assigning, deleting a folder keeps its playlists, damaged saved data."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import folders as fo  # noqa: E402

s = fo.empty()
s, abs_id, err = fo.create(s, "  ABS  ")
assert not err and s["folders"][0]["name"] == "ABS"

# names: required, unique ignoring case, capped, control characters dropped
assert fo.create(s, "   ")[2] == "Give the folder a name."
assert "already" in fo.create(s, "abs")[2] and fo.create(s, "abs")[0] is s
assert len(fo.clean_name("x" * 200)) == fo.MAX_NAME
assert fo.clean_name("Legs\x00\n day\t") == "Legs day"
s, legs_id, _ = fo.create(s, "<script>alert(1)</script>")  # stored as plain text; the UI escapes it
assert s["folders"][-1]["name"] == "<script>alert(1)</script>"[:fo.MAX_NAME]

# limit
big = fo.empty()
for i in range(fo.MAX_FOLDERS):
    big, _, e = fo.create(big, f"F{i}")
    assert not e
assert "up to" in fo.create(big, "One more")[2]

# assign and list
pls = ["Crunch day", "Plank day", "Leg day", "Arm day"]
s = fo.assign(s, "Crunch day", abs_id)
s = fo.assign(s, "Plank day", abs_id)
assert fo.playlists_in(s, abs_id, pls) == ["Crunch day", "Plank day"]
assert fo.unfiled(s, pls) == ["Leg day", "Arm day"]
assert fo.folder_of(s, "Crunch day")["name"] == "ABS" and fo.folder_of(s, "Leg day") is None
assert fo.assign(s, "Leg day", "nope") == s  # unknown folder: ignored
s = fo.assign(s, "Plank day", legs_id)  # moving it takes it out of the first folder
assert fo.playlists_in(s, abs_id, pls) == ["Crunch day"]
s = fo.assign(s, "Plank day", None)
assert "Plank day" not in s["assign"]

# rename a folder (own name is fine, someone else's is not) and a playlist (keeps its folder)
s, err = fo.rename(s, abs_id, "Abs")
assert not err and fo.folder_of(s, "Crunch day")["name"] == "Abs"
assert "already" in fo.rename(s, abs_id, "<script>alert(1)</script>")[1]
s = fo.rename_playlist(s, "Crunch day", "Crunch day 2")
assert fo.folder_of(s, "Crunch day 2")["name"] == "Abs" and "Crunch day" not in s["assign"]

# deleting a folder keeps its playlists, unfiled
s = fo.delete(s, abs_id)
assert fo.folder_of(s, "Crunch day 2") is None and fo.unfiled(s, ["Crunch day 2"]) == ["Crunch day 2"]

# damaged or hand-edited saved data never breaks anything
assert fo.normalize(None) == fo.empty() and fo.normalize("junk") == fo.empty()
bad = {"folders": [{"id": "a", "name": "Ok"}, {"id": "a", "name": "Dup"}, {"id": 5, "name": "x"}, {"id": "b", "name": " "}, "z"],
       "assign": {"P": "a", "Q": "gone", 7: "a"}}
good = fo.normalize(bad)
assert good == {"folders": [{"id": "a", "name": "Ok"}], "assign": {"P": "a"}}

# a name typed by a person is shown as plain text, never as a link or a picture (Streamlit titles/toasts parse Markdown)
import ui  # noqa: E402

assert ui.md_escape("[click](http://x)") == "\\[click\\]\\(http\\://x\\)"
assert ui.md_escape("![](http://x/a.png)").startswith("\\!\\[")
assert ui.md_escape("Plain Legs 2") == "Plain Legs 2"
assert "\\*\\*" in ui.md_escape("**bold**")

print("all passed")

"""Whatever the browser component sends back is checked before use."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from yt_marker import clean_marks, MAX_MARKS  # noqa: E402

assert clean_marks([{"start": 30, "end": 70}, {"start": 5, "end": 20}]) == [{"start": 5, "end": 20}, {"start": 30, "end": 70}]
assert clean_marks([{"start": 70, "end": 30}, {"start": -1, "end": 5}, {"start": 3, "end": 3}]) == []     # backwards / negative / empty
assert clean_marks([{"start": "12", "end": 40.9}]) == [{"start": 12, "end": 40}]                          # numbers as text are fine
assert clean_marks([{"start": 0, "end": 500}], total=300) == [] and clean_marks([{"start": 0, "end": 200}], total=300)
for junk in (None, "x", 5, {}, [None], [1, 2], [{"start": None, "end": 1}], [{"a": 1}], [{"start": float("inf"), "end": 1}], [{"start": [], "end": {}}]):
    assert clean_marks(junk) == [], junk
assert len(clean_marks([{"start": i, "end": i + 1} for i in range(100)])) == MAX_MARKS
print("all passed")

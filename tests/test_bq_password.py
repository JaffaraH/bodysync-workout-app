"""BigQuery backend password hashing (no network): new form is salted and slow, old form still works and asks to be upgraded."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import types  # noqa: E402

try:   # the Google library is optional; only the hashing helpers are tested here
    import google.cloud.bigquery  # noqa: F401
except ImportError:
    g, c = types.ModuleType("google"), types.ModuleType("google.cloud")
    c.bigquery = types.ModuleType("google.cloud.bigquery")
    g.cloud = c
    sys.modules.update({"google": g, "google.cloud": c, "google.cloud.bigquery": c.bigquery})

import db_bigquery as bq  # noqa: E402

a, b = bq._hash("secret pw"), bq._hash("secret pw")
assert a != b and a.startswith("pbkdf2$")                       # a random salt: equal passwords never look alike
assert bq._check(a, "secret pw") == (True, False)               # right, nothing to upgrade
assert bq._check(a, "Secret pw") == (False, False) and bq._check(a, "") == (False, False)
assert bq._check(bq._sha("old pw"), "old pw") == (True, True)   # an old account: right, and re-save it
assert bq._check(bq._sha("old pw"), "nope") == (False, False)   # a wrong password never triggers an upgrade
# damaged or odd stored values never raise and never let anyone in
for bad in (None, "", "pbkdf2$", "pbkdf2$zz$zz", "pbkdf2$00$", "pbkdf2$00$00$00", "x" * 5000):
    assert bq._check(bad, "anything")[0] is False, bad
assert bq._check(a, "x" * 100000)[0] is False                    # a very long guess is just wrong
print("all passed")

"""The public policy page must match PRIVACY.md, and the homepage must link to it (Google checks both)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "site"))
import build  # noqa: E402


def test_privacy_page_is_current():
    assert (ROOT / "site" / "privacy.html").read_text() == build.build(), "run: .venv/bin/python site/build.py"


def test_homepage_links_to_policy_and_app():
    home = (ROOT / "site" / "index.html").read_text()
    assert 'href="privacy.html"' in home and "bodysync-workout.streamlit.app" in home


def test_policy_covers_what_google_checks():
    text = (ROOT / "PRIVACY.md").read_text().lower()
    for needed in ("drive", "gemini", "delete", "api services user data policy", "limited use", "contact", "health"):
        assert needed in text, needed


def test_no_secrets_in_public_pages():
    for p in ("PRIVACY.md", "site/index.html"):
        t = (ROOT / p).read_text()
        assert "client_secret" not in t and "@gmail.com" not in t


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok ", name)
    print("all passed")

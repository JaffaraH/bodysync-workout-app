"""Read a public exercise-library web page the person pasted and list the moves on it (picture + title).

The goal is "paste a link, tap Save, start the workout": the person never has to hunt for pictures one by one.

Safety (this is the one place the app fetches an address the person typed):
  * only http(s), only public hosts (video_links.classify refuses private/loopback/link-local addresses);
  * every redirect is checked again, so a public page cannot bounce us to an internal address;
  * the host's DNS answer must be public too (a name that points at 127.0.0.1 is refused);
  * page and picture sizes are capped, pictures must really be pictures (checked with Pillow, not by trusting headers);
  * a short timeout, no cookies, no script is ever run - the page is only read as text.
The pictures are copied into the person's own storage (like saving an image from a browser) and the page address is kept
as the credit line. Nothing is sent anywhere else.
"""
import html as _html
import io
import ipaddress
import re
import socket
import time
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

import video_links

MAX_PAGE = 3_000_000      # bytes of HTML we will read
MAX_IMAGE = 4_000_000     # bytes per picture
MAX_MOVES = 40
TIMEOUT = 10
_SKIP = re.compile(r"logo|icon|sprite|avatar|favicon|banner|badge|payment|flag|\.svg", re.I)
_NAME_BAD = re.compile(r"^(img|image|photo|pic|screenshot|untitled|dsc|pxl)?[\W_]*\d*([_\-]\d+)*$", re.I)


# --- parsing (pure, tested) ----------------------------------------------------------------------------
class _Moves(HTMLParser):
    """Walks the page once. Each real picture starts a move; the next heading or link text after it names it."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.items, self._open, self._buf, self._tag = [], None, [], ""

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "img":
            src = a.get("data-src") or a.get("data-image") or a.get("src") or ""
            if src and not src.startswith("data:") and not _SKIP.search(src):
                self._open = {"src": src, "alt": (a.get("alt") or "").strip(), "title": ""}
                self.items.append(self._open)
        elif tag in ("h1", "h2", "h3", "h4", "h5", "h6", "figcaption", "a", "p"):
            if tag in ("a", "p") and self._tag and self._tag not in ("a", "p"):
                return   # a link inside a heading is part of the heading
            self._tag, self._buf = tag, []

    def handle_data(self, data):
        if self._tag:
            self._buf.append(data)

    def handle_endtag(self, tag):
        if tag == self._tag:
            text = re.sub(r"\s+", " ", "".join(self._buf)).strip()
            if self._open is not None and 2 <= len(text) <= 60 and tag != "p":
                # a heading names the move; link text (often a category like "Lower body/Calves") is only a fallback
                key = "link" if tag == "a" else "title"
                if not self._open.get(key):
                    self._open[key] = text
            self._tag, self._buf = "", []


def parse_moves(page_html, base_url):
    """[{'url', 'name', 'hint'}] in page order, one per picture that has a usable title. Duplicates are dropped. When the page has
    three or more animated pictures, only those are kept: they are the exercise demos, the rest is decoration."""
    p = _Moves()
    p.feed(page_html[:MAX_PAGE])
    out, seen = [], set()
    for it in p.items:
        url = urljoin(base_url, _html.unescape(it["src"]).split(" ")[0])
        name = it["title"] or it.get("link", "") or ("" if _NAME_BAD.match(re.sub(r"\.\w+$", "", it["alt"])) else it["alt"])
        name = re.sub(r"^\s*\d{1,3}[.)\s]+(?=\D)", "", name).strip()[:50]   # "01 Squat" -> "Squat"
        if url in seen or not name or urlparse(url).scheme not in ("http", "https"):
            continue
        seen.add(url)
        out.append({"url": url, "name": name, "hint": it.get("link", "") if it["title"] else ""})  # hint: the page's own label
    gifs = [m for m in out if re.search(r"\.(gif|webp)(\?|$)", m["url"], re.I)]
    return gifs if len(gifs) >= 3 else out   # a page of animated demos: skip its still banner and photos


# --- fetching (guarded) --------------------------------------------------------------------------------
def public(host):
    """True when every address this name resolves to is a public one."""
    infos = None
    for attempt in range(3):   # a name lookup can fail for a moment (seen with Pinterest's picture host): try again
        try:
            infos = socket.getaddrinfo(host, None)
            break
        except OSError:
            time.sleep(0.4 * (attempt + 1))
    if infos is None:
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_unspecified or ip.is_multicast:
            return False
    return bool(infos)


def get(url, limit, session=None, resolver=public):
    """The bytes at url (see fetch)."""
    return fetch(url, limit, session, resolver)[0]


def fetch(url, limit, session=None, resolver=public):
    """(bytes, final address) of url, following up to 4 redirects and re-checking each hop. Raises ValueError with a
    plain message. session and resolver can be replaced in tests so they run offline."""
    import requests

    s = session or requests.Session()
    for _ in range(5):
        link = video_links.classify(url)
        host = urlparse(link.url).hostname if link.url else None
        if link.kind == "rejected" or not host or not resolver(host):
            raise ValueError("That address isn't a public website.")
        try:
            r = s.get(link.url, stream=True, timeout=TIMEOUT, allow_redirects=False,
                      headers={"User-Agent": "BodySync/1.0 (personal workout app)"})
        except requests.RequestException:
            raise ValueError("Couldn't reach that page. Check the link and try again.")
        if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("location"):
            url = urljoin(link.url, r.headers["location"])
            continue
        if r.status_code != 200:
            raise ValueError("That page didn't open. It may be private or gone.")
        data = b""
        for chunk in r.iter_content(65536):
            data += chunk
            if len(data) > limit:
                raise ValueError("That is too big to read.")
        return data, link.url
    raise ValueError("That link keeps redirecting.")


def find_moves(url, **kw):
    """The moves on a page: [{'url', 'name'}]. Raises ValueError (plain message) when it can't."""
    page = get(url, MAX_PAGE, **kw).decode("utf-8", "replace")
    moves = parse_moves(page, url)
    if not moves:
        raise ValueError("I couldn't find exercises with pictures on that page. "
                         "You can save its pictures and use Add from pictures instead.")
    return moves


def fetch_picture(url, **kw):
    """One move's picture as bytes, verified to be a real image. Raises ValueError."""
    from PIL import Image

    data = get(url, MAX_IMAGE, **kw)
    try:
        Image.open(io.BytesIO(data)).verify()
    except Exception:
        raise ValueError("That picture couldn't be read.")
    return data

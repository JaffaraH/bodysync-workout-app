"""Reading an exercise-library page, and refusing unsafe addresses. Fully offline: the network is faked."""
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import page_import as pi  # noqa: E402

PAGE = """
<header><a href="/"><img src="https://x.com/logo_brand.png" alt="Brand logo"></a></header>
<ul>
 <li><a href="/v/1"><img data-src="//cdn.x.com/1_1.gif?format=750w" alt="1_1.gif"></a><h3><a href="/v/1">01 Base Platform Calf Raise</a></h3></li>
 <li><a href="/v/2"><img src="/img/2_1.gif" alt="2_1.gif"></a><h3>02. Seated Row</h3></li>
 <li><img src="/img/3.gif" alt="Goblet squat"></li>
 <li><img src="/img/2_1.gif" alt="dup"><h3>Seated Row again</h3></li>
 <li><img src="/img/4.gif" alt="IMG_4"></li>
</ul>"""
m = pi.parse_moves(PAGE, "https://www.x.com/workout")
assert [x["name"] for x in m] == ["Base Platform Calf Raise", "Seated Row", "Goblet squat"], m
assert m[0]["url"] == "https://cdn.x.com/1_1.gif?format=750w" and m[1]["url"] == "https://www.x.com/img/2_1.gif"
assert pi.parse_moves("<p>nothing here</p>", "https://x.com") == []
many = "<img src='/hero.jpg' alt='x'><h1>Library</h1>" + "".join(f"<img src='/g{i}.gif'><h3>Move {i}</h3>" for i in range(4))
got = pi.parse_moves(many, "https://x.com")
assert [x["name"] for x in got] == [f"Move {i}" for i in range(4)], got      # the hero photo is left out
real = "<img src='/r.gif'><ul><li><a href='/x'>Lower body/Calves</a></li></ul><h3><a href='/v'>01 Base Calf Raise</a></h3>"
assert pi.parse_moves(real * 1 + "<img src='/s.gif'><h3>A</h3><img src='/t.gif'><h3>B</h3>", 'https://x.com')[0]['name'] == 'Base Calf Raise' and pi.parse_moves(real + "<img src='/s.gif'><h3>A</h3><img src='/t.gif'><h3>B</h3>", 'https://x.com')[0]['hint'] == 'Lower body/Calves'
cat = "<img src='/c.gif'><ul><li><a href='/x'>Lower body/Calves</a></li></ul><h3>03 Calf Raise</h3>" * 1
assert pi.parse_moves(cat + "<img src='/d.gif'><h3>A</h3><img src='/e.gif'><h3>B</h3>", "https://x.com")[0]["name"] == "Calf Raise"
assert len(pi.parse_moves("<img src='/a.jpg'><h3>Lunge</h3><img src='/b.png'><h3>Plank</h3>", "https://x.com")) == 2


class Resp:
    def __init__(self, status=200, body=b"", location=None):
        self.status_code, self.body, self.headers = status, body, ({"location": location} if location else {})

    def iter_content(self, n):
        yield self.body


class Sess:
    """Fake requests.Session: a table of url -> Resp, records what was asked."""
    def __init__(self, table):
        self.table, self.asked = table, []

    def get(self, url, **kw):
        assert kw.get("allow_redirects") is False  # redirects are followed by us, one checked hop at a time
        self.asked.append(url)
        return self.table[url]


ok = lambda host: not host.startswith("internal")  # noqa: E731
s = Sess({"https://a.com/w": Resp(body=PAGE.encode())})
assert len(pi.find_moves("https://a.com/w", session=s, resolver=ok)) == 3

for bad, why in [("http://127.0.0.1/", "private"), ("file:///etc/passwd", "scheme"), ("https://internal.corp/x", "dns")]:
    try:
        pi.get(bad, 100, session=Sess({}), resolver=ok); raise SystemExit(f"allowed {bad}")
    except ValueError as e:
        assert "public" in str(e), (bad, e)

# a public page that redirects to an internal address is stopped at the second hop
s = Sess({"https://a.com/r": Resp(302, location="http://169.254.169.254/latest/meta-data")})
try:
    pi.get("https://a.com/r", 100, session=s, resolver=ok); raise SystemExit("followed redirect")
except ValueError:
    assert s.asked == ["https://a.com/r"]
# an endless redirect loop, a 404, and an oversized page all end with a plain message
for table, expect in [({"https://a.com/l": Resp(302, location="https://a.com/l")}, "redirecting"),
                      ({"https://a.com/l": Resp(404)}, "didn't open"), ({"https://a.com/l": Resp(body=b"x" * 500)}, "too big")]:
    try:
        pi.get("https://a.com/l", 100, session=Sess(table), resolver=ok); raise SystemExit("no error")
    except ValueError as e:
        assert expect in str(e), e
# pictures must really be pictures
from PIL import Image  # noqa: E402
buf = io.BytesIO(); Image.new("RGB", (4, 4)).save(buf, "GIF")
assert pi.fetch_picture("https://a.com/p.gif", session=Sess({"https://a.com/p.gif": Resp(body=buf.getvalue())}), resolver=ok)
try:
    pi.fetch_picture("https://a.com/p.gif", session=Sess({"https://a.com/p.gif": Resp(body=b"<html>nope")}), resolver=ok)
    raise SystemExit("accepted a non-picture")
except ValueError:
    pass
print("all passed")

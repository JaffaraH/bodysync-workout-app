"""Link workouts: clean addresses, short links, titles/thumbnails, embeds, and the workout part of a talking video. Offline."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import link_meta as lm  # noqa: E402


class Resp:
    def __init__(self, status=200, body=b"", location=None):
        self.status_code, self.body, self.headers = status, body, ({"location": location} if location else {})

    def iter_content(self, n):
        yield self.body


class Sess:
    def __init__(self, table):
        self.table, self.asked = table, []

    def get(self, url, **kw):
        self.asked.append(url)
        return self.table[url] if url in self.table else Resp(404)


ok = lambda host: True  # noqa: E731

# addresses are cleaned: playlists, invitations, tracking
assert lm.canonical("https://www.youtube.com/watch?v=I86k4ZuGJc0&list=PLj4iGzpFwLPY1tzTe2uNGm2LJLV-2lPSK&index=2") == "https://www.youtube.com/watch?v=I86k4ZuGJc0"
assert lm.canonical("https://www.pinterest.com/pin/837177018270960365/sent/?invite_code=abc&sender=123&sfo=1") == "https://www.pinterest.com/pin/837177018270960365/"
assert lm.canonical("https://www.instagram.com/reel/DgIdwu3B8gG/?utm_source=ig_web_button_share_sheet&evlk=xx") == "https://www.instagram.com/reel/DgIdwu3B8gG/"
assert lm.canonical("javascript:alert(1)") == ""

# a short link is followed through known hosts only, and comes back clean
s = Sess({"https://pin.it/326zRCnpV": Resp(308, location="https://api.pinterest.com/url_shortener/326zRCnpV/redirect/"),
          "https://api.pinterest.com/url_shortener/326zRCnpV/redirect/": Resp(302, location="https://www.pinterest.com/pin/837177018270960365/sent/?invite_code=z&sender=9"),
          "https://www.pinterest.com/pin/837177018270960365/sent/?invite_code=z&sender=9": Resp(body=b"<html>")})
assert lm.resolve("https://pin.it/326zRCnpV", session=s, resolver=ok) == "https://www.pinterest.com/pin/837177018270960365/"
s = Sess({"https://pin.it/x": Resp(302, location="https://evil.example.com/steal")})
s.table["https://evil.example.com/steal"] = Resp(body=b"x")
try:
    lm.resolve("https://pin.it/x", session=s, resolver=ok); raise SystemExit("followed a stranger")
except ValueError:
    pass
s = Sess({"https://pin.it/gone": Resp(302, location="https://www.pinterest.com/?show_error=true"), "https://www.pinterest.com/?show_error=true": Resp(body=b"x")})
try:
    lm.resolve("https://pin.it/gone", session=s, resolver=ok); raise SystemExit("accepted a removed pin")
except ValueError as e:
    assert "removed" in str(e)
assert lm._clean_title("Pinterest") == "" and lm._clean_title("Instagram") == ""
assert lm.resolve("https://www.youtube.com/watch?v=I86k4ZuGJc0&list=PL1") == "https://www.youtube.com/watch?v=I86k4ZuGJc0"

# titles and thumbnails
yt = Resp(body=json.dumps({"title": "Beginner Calisthenics Workout", "author_name": "Minus The Gym"}).encode())
s = Sess({"https://www.youtube.com/oembed?format=json&url=https%3A%2F%2Fwww.youtube.com%2Fwatch%3Fv%3Day15dc2cvm0": yt})
m = lm.meta("https://www.youtube.com/watch?v=ay15dc2cvm0", session=s, resolver=ok)
assert m["title"] == "Beginner Calisthenics Workout" and m["author"] == "Minus The Gym" and "ay15dc2cvm0" in m["thumb"]
page = ('<meta property="og:title" content="Workout deets: 5 min total - 40 sec on, 20 off | Core, abs, #coreworkouts" />'
        '<meta property="og:image" content="https://i.pinimg.com/736x/c4/a.jpg"/><meta property="og:description" content="Jul 13 &amp; more"/>')
s = Sess({"https://www.pinterest.com/pin/782007922841356382/": Resp(body=page.encode())})
m = lm.meta("https://www.pinterest.com/pin/782007922841356382/", session=s, resolver=ok)
assert m["title"] == "Workout deets: 5 min total - 40 sec on, 20 off" and m["thumb"].endswith("a.jpg") and "&" in m["text"]
ig = '<meta property="og:title" content="Camilla on Instagram: &quot;I finally got my push-ups this year&quot;" />'
assert lm._clean_title('Camilla Manor on Instagram: "I finally got my push-ups this year"') == "I finally got my push-ups this year"
# a site that tells us nothing, or errors, still gives a usable result and never raises
m = lm.meta("https://www.instagram.com/reel/AbC123/", session=Sess({}), resolver=ok)
assert m["kind"] == "instagram" and m["title"] == "" and m["url"]
assert lm.meta("file:///etc/passwd")["kind"] == "rejected"

# embeds: the site's own player; YouTube plays only the chosen part, on a loop
assert lm.embed_url("youtube", "https://www.youtube.com/watch?v=ay15dc2cvm0") == "https://www.youtube-nocookie.com/embed/ay15dc2cvm0"
src = lm.player_src({"kind": "youtube", "url": "https://www.youtube.com/watch?v=ay15dc2cvm0", "start": 95, "end": 140})
assert "start=95" in src and "end=140" in src and "loop=1" in src and "mute=1" in src and "controls=0" in src and src.startswith("https://www.youtube-nocookie.com/embed/")
whole = lm.player_src({"kind": "youtube", "url": "https://www.youtube.com/watch?v=ay15dc2cvm0"})
assert "end=" not in whole and "controls=0" not in whole and "mute=1" not in whole   # no part chosen: the normal player
assert lm.embed_url("instagram", "https://www.instagram.com/reel/DgIdwu3B8gG/") == "https://www.instagram.com/reel/DgIdwu3B8gG/embed"
assert lm.embed_url("pinterest", "https://www.pinterest.com/pin/837177018270960365/").endswith("id=837177018270960365")
assert lm.embed_url("facebook", "https://facebook.com/x") == "" and lm.embed_url("youtube", "nonsense") == ""

# the workout part of a talking video: pasted chapter list -> windows without the talking
assert [lm.seconds(x) for x in ("1:05", "1:02:03", "90", "1m30s", "abc", "")] == [65, 3723, 90, 90, None, None]
desc = "Intro 0:00\n0:45 Goblet squat\nPush-ups - 2:10\nno time here\n3:30 Outro and thanks\n"
marks = lm.timestamps(desc)
assert marks == [(0, "Intro"), (45, "Goblet squat"), (130, "Push-ups"), (210, "Outro and thanks")], marks
assert lm.windows(marks, 300) == [(45, 130, "Goblet squat"), (130, 210, "Push-ups")]
assert lm.windows([(10, "Squat")], 0) == [(10, 70, "Squat")] and lm.timestamps("") == [] and lm.timestamps(None) == []
# exact ranges, written the way the owner writes them (talking video with three real moves)
r = lm.ranges("* 4:33 - 4:35 is good enough next\n* 8:15- 8:29\n* 10:04-10:07 and another alt. later\n* ngl this a bad video")
assert [(a, b) for a, b, _ in r] == [(273, 275), (495, 509), (604, 607)], r
assert [x[2] for x in r] == ["", "", ""], r      # the owner's notes are not names
assert lm.ranges("1:00 to 1:30 Squat")[0] == (60, 90, "Squat") and lm.ranges("5:00 - 4:00") == [] and lm.ranges("0:45 Squat") == [] and lm.ranges(None) == []
# the owner's Pinterest notes, sloppy as typed: bare seconds, leading colons, a stray semicolon, many ranges on one line
sloppy = "06 - 0:09\n:10-:14\n:15-:017\n0:18- :20\n\n;21-:24\n:25 - :31 : 32-:35 :37-39\n\n:40-:44"
got = [(a, b) for a, b, _ in lm.ranges(sloppy)]
assert got == [(6, 9), (10, 14), (15, 17), (18, 20), (21, 24), (25, 31), (32, 35), (37, 39), (40, 44)], got
assert lm.ranges("1:05 - 1:30 Squat")[0] == (65, 90, "Squat") and lm.ranges("9 - 3") == [] and lm.ranges("sets 3 x 10") == []
# other ways people write a range: hours, arrows, tildes, words, seconds with an s, a repeated line
assert lm.ranges("1:02:03 - 1:02:10 Long")[0] == (3723, 3730, "Long")
assert [x[:2] for x in lm.ranges("0:06 -> 0:09\n0:10~0:14\n6s-9s\n0:20 till 0:25\n0:06-0:09")] == [(6, 9), (10, 14), (20, 25)]
assert lm.ranges("0:06 - 0:09 knee push-ups\n0:10 - 0:40 plank hold")[1] == (10, 40, "plank hold")   # a hold is just a long part

# --- transcripts: the exercise is found where it is named; chatter is not ---------------------------------------------
NAMES = ["Barbell Hip Thrust", "Smith Single-Leg Split Squat", "Romanian Deadlift", "Decline Push-Up", "Squat", "Burpee", "Plank"]
TALK = "\n".join(f"{m}:{s:02d}\n{x}" for m, s, x in [
    (0, 0, "hey guys welcome back to the channel today we talk about alternatives"),
    (0, 30, "so the first one is the split squat which is great for quads"),
    (1, 20, "next up is the hip thrust you can do this with your back on a couch"),
    (2, 30, "before the next one a word from our sponsor"),
    (2, 50, "now the romanian deadlift is the hinge i like"),
    (3, 15, "and the push-up is the bench press alternative"),
    (3, 40, "squat squat squat if you like to squat and plank and burp"),
    (3, 50, "see you next week and remember to subscribe to the channel")])
assert lm.looks_like_transcript(TALK)
got = lm.from_transcript(TALK, NAMES)
assert [g[2] for g in got] == ["Split Squat", "Hip Thrust", "Romanian Deadlift", "Push Up"], got   # 4 real, none of the chatter
assert [g[:2] for g in got][:2] == [(30, 50), (80, 100)] and got[2][1] == 190 and got[3][0] == 195
# a time and its words on ONE line works the same
one = "\n".join(f"{a}:{b:02d} {c}" for a, b, c in [(0, 0, "hello everyone and welcome"), (0, 30, "first the split squat for you today"),
                                                   (1, 0, "keep going and breathe nice and slow"), (1, 20, "then a romanian deadlift to finish up"),
                                                   (1, 40, "that is all for today see you soon"), (2, 0, "thanks for watching it all the way"),
                                                   (2, 10, "bye for now everyone from me"), (2, 20, "see you next time then")])
assert [g[2] for g in lm.from_transcript(one, NAMES)] == ["Split Squat", "Romanian Deadlift"]
# the same exercise said again within 25 s stays one part; said again later it is a new part
rep = "\n".join(f"0:{s:02d} we do the hip thrust now and keep the hip thrust going strong" for s in (10, 20)) + "\n" + "\n".join(
    f"1:{s:02d} fill the line with some more words please" for s in range(10, 70, 10))
assert [g[:2] for g in lm.from_transcript(rep, NAMES)] == [(10, 30)]
# a short chapter list or range list is NOT a transcript (it keeps its own, simpler, path)
assert not lm.looks_like_transcript("0:00 Intro\n0:45 Squat\n2:10 Lunge") and not lm.looks_like_transcript("4:33 - 4:35 Squat")
# break it: empty, None, no times, no names, huge, one word that is only half a name
assert lm.from_transcript("", NAMES) == [] and lm.from_transcript(None, NAMES) == [] and lm.from_transcript(TALK, []) == []
assert not lm.looks_like_transcript("just words with no times at all " * 50) and lm.transcript_lines(None) == []
assert lm.from_transcript("0:01\nsquat\n0:20\nplank\n" * 3, NAMES) == []                 # one common word alone does not count
assert len(lm.from_transcript("\n".join(f"{i // 60}:{i % 60:02d} do the burpee and the romanian deadlift again now" for i in range(0, 4000, 30)), NAMES)) <= 20
print("all passed")

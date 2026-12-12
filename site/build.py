"""Builds site/privacy.html from PRIVACY.md (one source of truth). Run:  .venv/bin/python site/build.py

site/ is the public homepage + policy Google asks for. It only matters if Google requires them on a domain you own
(see notes/GOOGLE_PUBLISH.md). Serve the folder with GitHub Pages on your own domain.
"""
import html
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>BodySync privacy policy</title><style>body{{font:16px/1.6 system-ui,sans-serif;max-width:46rem;margin:2rem auto;padding:0 1rem;color:#1d1d1f}}
table{{border-collapse:collapse}}td,th{{border:1px solid #ccc;padding:.4rem .6rem;text-align:left;vertical-align:top}}a{{color:#0b57d0}}</style></head>
<body><p><a href="index.html">&larr; BodySync home</a></p>
{body}
</body></html>
"""


def _inline(t):
    t = html.escape(t, quote=False)
    t = re.sub(r"&lt;(https?://[^ &]+)&gt;", r'<a href="\1">\1</a>', t)
    t = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r'<a href="\2">\1</a>', t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"`(.+?)`", r"<code>\1</code>", t)
    return re.sub(r"\*(.+?)\*", r"<em>\1</em>", t)


def convert(md):
    out, items, rows = [], [], []

    def flush():
        if items:
            out.append("<ul>" + "".join(f"<li>{i}</li>" for i in items) + "</ul>")
            items.clear()
        if rows:
            head, *body = rows
            th = "".join(f"<th>{c}</th>" for c in head)
            out.append(f"<table><tr>{th}</tr>" + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in body) + "</table>")
            rows.clear()

    for line in md.splitlines():
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if not all(set(c) <= set("-: ") for c in cells):
                rows.append([_inline(c) for c in cells])
            continue
        flush()
        if line.startswith("- "):
            items.append(_inline(line[2:]))
        elif line.startswith("## "):
            out.append(f"<h2>{_inline(line[3:])}</h2>")
        elif line.startswith("# "):
            out.append(f"<h1>{_inline(line[2:])}</h1>")
        elif line.strip():
            out.append(f"<p>{_inline(line)}</p>")
    flush()
    return "\n".join(out)


def build():
    md = (HERE.parent / "PRIVACY.md").read_text()
    return PAGE.format(body=convert(md))


if __name__ == "__main__":
    (HERE / "privacy.html").write_text(build())
    print("wrote site/privacy.html")

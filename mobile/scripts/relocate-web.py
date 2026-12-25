"""Make an `expo export --platform web` build work from any sub-folder (e.g. a hosted preview).

Expo writes absolute paths ("/_expo/static/...", "/assets/..."). Here they become
"<folder the page was loaded from> + path", recorded once at start-up by a tiny inline script,
so later client-side navigation (/market/1) doesn't break chunk loading. Folders starting with "_"
are renamed, since some hosts reserve them.

  python scripts/relocate-web.py dist-demo dist-pub
"""
import pathlib
import re
import shutil
import sys

src, dst = map(pathlib.Path, sys.argv[1:3])
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)
web = dst / "_expo/static/js/web"
renames = {f.name: re.sub(r"^_+", lambda m: "u" * len(m.group()), f.name) for f in web.iterdir()}
shutil.move(dst / "_expo", dst / "xpo")
for old, new in renames.items():
    if old != new:
        (dst / "xpo/static/js/web" / old).rename(dst / "xpo/static/js/web" / new)


def fix_names(t: str) -> str:
    t = t.replace("/_expo/static/js/web/", "/xpo/static/js/web/")
    for old, new in renames.items():
        if old != new:
            t = t.replace("/xpo/static/js/web/" + old, "/xpo/static/js/web/" + new)
    return t


for js in dst.rglob("*.js"):
    t = fix_names(js.read_text())
    t = re.sub(r'"/((?:xpo|assets)/[^"]*)"', r'(globalThis.__AM_BASE+"\1")', t)
    js.write_text(t)
idx = dst / "index.html"
h = fix_names(idx.read_text())
h = h.replace('src="/xpo/', 'src="./xpo/').replace('<link rel="icon" href="/favicon.ico"/>', '')
# favicon from the load-time base: a relative href breaks once the app changes the URL (e.g. /exports/LKA)
h = h.replace("</head>", "<script>(function(){var l=document.createElement('link');l.rel='icon';"
              "l.href=location.origin+globalThis.__AM_BASE+'favicon.ico';document.head.appendChild(l)})()</script></head>", 1)
h = h.replace("<head>", "<head><script>globalThis.__AM_BASE=location.pathname.replace(/[^/]*$/,'')</script>", 1)
idx.write_text(h)
print("relocated", dst)

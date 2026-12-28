"""Checks the home page scenes before the site is published.

Usage:  python3 tools/check_scenes.py <folder that Cloudflare serves>      (for example: site)

Each project stop on the home page has one day scene and one night scene. This script checks that:
  - there is one stop per project, in the order of ORDER, each inside the right line group,
  - each stop has exactly one day and one night scene with the same data-line,
  - each scene title is the project's name, and each scene link is a relative work/<slug>/ that exists,
  - scenes contain no http(s) links, and there is no video, img, mp4, webm, ttf, woff or Archivo in the site,
  - the film credit appears exactly once, in the footer of index.html, and nowhere else in site/ or tools/scenes,
  - every <use href="#shape-..."> has a matching symbol, and every local href or src points at a real file,
  - index.html stays within its size budget.
Standard library only.
"""

import gzip
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_site as B  # noqa: E402  (only reads P, ORDER and LINE_OF)

# index.html was 18,741 bytes (4,453 gzipped) before the scenes. The scenes may add up to 150 KB raw / 35 KB gzip.
RAW_MAX = 18_741 + 150_000
GZIP_MAX = 4_453 + 35_000

FILM = "tomorrowland"
BANNED = ["archivo", "battlefront", "incredibles", "fantastic four", "fantastic-four"]
BANNED_FILES = (".mp4", ".webm", ".ttf", ".woff", ".woff2", ".otf")
TEXT_FILES = (".html", ".css", ".js", ".svg", ".json", ".md", ".txt", ".xml", "_headers")
VOID = {"meta", "link", "br", "hr", "img", "input", "source", "area", "base", "col", "embed", "wbr", "use", "path",
        "circle", "rect", "line", "ellipse", "polygon", "polyline", "stop"}


class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.stops = []        # dicts: group line, scenes
        self.refs = []         # (attr, value) for href and src
        self.uses = []
        self.symbols = set()
        self.tags = set()
        self.footer = ""
        self.cur_stop = None
        self.cur_scene = None
        self.in_h4 = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.tags.add(tag)
        cls = (a.get("class") or "").split()
        for k in ("href", "src"):
            if a.get(k) is not None:
                if tag == "use":
                    self.uses.append(a[k])
                else:
                    self.refs.append(a[k])
        if tag == "symbol" and a.get("id"):
            self.symbols.add(a["id"])
        group = next((s[1].get("data-line") for s in reversed(self.stack) if "group" in (s[1].get("class") or "").split()), None)
        if "pstop" in cls:
            self.cur_stop = {"id": a.get("id"), "group": group, "scenes": []}
            self.stops.append(self.cur_stop)
        if tag == "section" and self.cur_stop is not None and ("sc-day" in cls or "sc-night" in cls):
            self.cur_scene = {"kind": "day" if "sc-day" in cls else "night", "line": a.get("data-line"),
                              "h4": "", "links": [], "http": 0}
            self.cur_stop["scenes"].append(self.cur_scene)
        if self.cur_scene is not None:
            if tag == "h4":
                self.in_h4 = True
            if tag == "a" and a.get("href") is not None:
                self.cur_scene["links"].append(a["href"])
            for k in ("href", "src"):
                if re.match(r"(?i)https?:", a.get(k) or ""):
                    self.cur_scene["http"] += 1
        if tag not in VOID:
            self.stack.append((tag, a, bool(self.cur_scene is not None and self.stack is not None)))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID and self.stack and self.stack[-1][0] == tag:
            self.stack.pop()

    def handle_endtag(self, tag):
        if tag == "h4":
            self.in_h4 = False
        if tag in VOID:
            return
        while self.stack:
            t, a, _ = self.stack.pop()
            if t == "section" and self.cur_scene is not None and ("sc-day" in (a.get("class") or "").split() or "sc-night" in (a.get("class") or "").split()):
                self.cur_scene = None
            if t == "div" and "pstop" in (a.get("class") or "").split():
                self.cur_stop = None
            if t == tag:
                break

    def handle_data(self, data):
        if self.in_h4 and self.cur_scene is not None:
            self.cur_scene["h4"] += data
        if any(s[0] == "footer" for s in self.stack):
            self.footer += data


def parse(path):
    p = Page()
    p.feed(path.read_text(encoding="utf-8"))
    p.close()
    return p


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    site = Path(sys.argv[1]).resolve()
    scenes_dir = HERE / "scenes"
    errors = []
    err = errors.append

    index = site / "index.html"
    if not index.is_file():
        print("FAIL: no index.html in", site)
        return 1
    home = parse(index)
    by_slug = {p["slug"]: p for p in B.P}

    # 1. Stops, order, group, scenes
    got = [(s["id"] or "").removeprefix("p-") for s in home.stops]
    if got != list(B.ORDER):
        err(f"stops are {got}, expected {list(B.ORDER)}")
    for s in home.stops:
        slug = (s["id"] or "").removeprefix("p-")
        p = by_slug.get(slug)
        if not p:
            err(f"unknown stop {s['id']}")
            continue
        if s["group"] != B.LINE_OF[slug]:
            err(f"{slug}: stop is in group {s['group']}, expected {B.LINE_OF[slug]}")
        kinds = sorted(sc["kind"] for sc in s["scenes"])
        if kinds != ["day", "night"]:
            err(f"{slug}: scenes are {kinds}, expected one day and one night")
        for sc in s["scenes"]:
            if sc["line"] != p["line"]:
                err(f"{slug} {sc['kind']}: data-line {sc['line']!r}, expected {p['line']!r}")
            if sc["h4"].strip() != p["name"]:
                err(f"{slug} {sc['kind']}: title {sc['h4'].strip()!r}, expected {p['name']!r}")
            want = f"work/{slug}/"
            if sc["links"] != [want]:
                err(f"{slug} {sc['kind']}: links {sc['links']}, expected [{want!r}]")
            if sc["http"]:
                err(f"{slug} {sc['kind']}: {sc['http']} http(s) link(s) inside the scene")
            if not (site / want / "index.html").is_file():
                err(f"{slug} {sc['kind']}: {want}index.html does not exist")

    # 2. Banned things anywhere in site/
    for f in sorted(site.rglob("*")):
        if f.is_file() and f.suffix.lower() in BANNED_FILES:
            err(f"banned file {f.relative_to(site)}")
    for f in sorted(site.rglob("*.html")):
        pg = home if f == index else parse(f)
        for t in ("video", "img", "source", "audio", "canvas", "iframe", "object", "embed"):
            if t in pg.tags:
                err(f"{f.relative_to(site)}: <{t}> is not allowed")

    # 3. Film credit: once in site/, in the footer of index.html. Never in tools/scenes. Other films never.
    film_hits = []
    roots = [(site, "site"), (scenes_dir, "tools/scenes")]
    for root, label in roots:
        for f in sorted(root.rglob("*")):
            if not f.is_file() or not (f.suffix.lower() in TEXT_FILES or f.name in TEXT_FILES):
                continue
            text = f.read_text(encoding="utf-8", errors="replace").lower()
            film_hits += [f"{label}/{f.relative_to(root)}"] * text.count(FILM)
            for word in BANNED:
                if word in text:
                    err(f"{label}/{f.relative_to(root)}: contains {word!r}")
    if film_hits != ["site/index.html"]:
        err(f"film name found {len(film_hits)} time(s) at {film_hits}, expected exactly once in site/index.html")
    elif FILM not in home.footer.lower():
        err("the film name in index.html is not inside the footer")

    # 4. Sprite symbols and local references
    for pg_file in sorted(site.rglob("*.html")):
        pg = home if pg_file == index else parse(pg_file)
        for u in pg.uses:
            if u.startswith("#") and u[1:] not in pg.symbols:
                err(f"{pg_file.relative_to(site)}: <use href={u!r}> has no matching symbol")
        for r in pg.refs:
            if re.match(r"(?i)([a-z][a-z0-9+.-]*:|//|#)", r):
                continue
            target = r.split("#")[0].split("?")[0]
            if not target:
                continue
            base = site if target.startswith("/") else pg_file.parent
            path = (base / target.lstrip("/")).resolve()
            if path.is_dir():
                path = path / "index.html"
            if not path.is_file():
                err(f"{pg_file.relative_to(site)}: {r!r} does not resolve to a file")

    # 5. Size budget
    raw = index.stat().st_size
    gz = len(gzip.compress(index.read_bytes(), 9))
    if raw > RAW_MAX:
        err(f"index.html is {raw} bytes, budget {RAW_MAX}")
    if gz > GZIP_MAX:
        err(f"index.html is {gz} bytes gzipped, budget {GZIP_MAX}")

    if errors:
        print("FAIL: scenes check")
        for m in errors:
            print("  -", m)
        return 1
    print(f"ok: {len(home.stops)} stops, 2 scenes each; index.html {raw} bytes ({gz} gzipped); film credit once, in the footer")
    return 0


if __name__ == "__main__":
    sys.exit(main())

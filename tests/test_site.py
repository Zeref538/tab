"""The public pages must not contain a number anybody typed.

A figure retyped from a terminal onto a portfolio page will be wrong within a
month, and wrong in the flattering direction. So the pages are generated, and
these checks are what stop them quietly becoming hand-maintained again.

Run: pytest tests/test_site.py -q      (or: python tests/test_site.py)
"""

import json
import re
import sys
from html import unescape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import build_site  # noqa: E402
from tab import demo  # noqa: E402

SITE, SOURCE = ROOT / "site", ROOT / "tools" / "site"
DATA = build_site.payload()

# Digits followed by a percent sign, or a fraction like 89/100. Either one in
# a template means somebody typed a measurement into the page.
TYPED_FIGURE = re.compile(r"\d+(?:\.\d+)?\s*%|\b\d+\s*/\s*\d{2,}\b")


def page(name: str) -> str:
    return (SITE / name).read_text(encoding="utf-8")


def words(html: str) -> str:
    """What a visitor reads: no tags, one space between words."""
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", html)).split())


def test_no_figure_is_typed_into_the_templates():
    """The check that keeps the rest honest. Every measured number arrives
    through build_site.facts(), so the templates themselves hold none."""
    allowed = {"12%"}   # the Philippine VAT rate: a fact of law, not a result
    for source in SOURCE.glob("*.html"):
        found = {f.strip() for f in TYPED_FIGURE.findall(source.read_text(encoding="utf-8"))}
        assert not found - allowed, f"{source.name}: {found - allowed}"


def test_the_published_pages_are_the_ones_the_results_make():
    """An edit to site/, or a new result without a rebuild, both fail here.

    The recorded run is taken afresh on every build, so its timings may move.
    """
    def still(text: str) -> str:
        return re.sub(r"\d+(\.\d+)? ?(ms|s)\b", "", text)

    for name, text in build_site.render(DATA).items():
        assert still(page(name)) == still(text), f"run tools/build_site.py: {name} is old"
    for name in ("site.css", "site.js", "demo.js"):
        assert page(name) == (SOURCE / name).read_text(encoding="utf-8"), name
    local = build_site.LOCAL_DEMO.read_text(encoding="utf-8")
    assert local == build_site.standalone(page("demo.html")), "run tools/build_site.py"


def test_the_front_page_figures_are_the_ones_measured():
    """Read back out of the finished page, not out of the code that wrote it."""
    second = json.loads((ROOT / "results" / "two-readers-second-190.json")
                        .read_text(encoding="utf-8"))[0]
    new, text = second["new"], words(page("index.html"))
    assert new["saved, wrong total"] == 0
    for figure in (second["n"], new["saved"], new["saved, any wrong field"]):
        assert re.search(rf"\b{figure}\b", text), f"{figure} is missing from the front page"


def test_the_recorded_run_has_every_outcome_in_it():
    """If it only ever showed the receipts that worked it would be an advert,
    not a demonstration."""
    replay = DATA["replay"]
    outcomes = {r["outcome"] for r in replay}
    assert {"committed", "needs_review", "duplicate", "unreadable"} <= outcomes, outcomes
    assert any(c["status"] == "fail" for r in replay if r["outcome"] == "needs_review"
               for c in r["checks"]), "a held receipt has to show which check failed"


def test_no_philippine_accuracy_claim_is_made():
    """Gate D of Phase 0 is still open: CORD is Indonesian. Until ~50 real
    Philippine receipts are hand-labelled, no PH or VAT figure may appear."""
    text = words(page("numbers.html"))
    assert "CORD is a corpus of Indonesian receipts" in text
    assert "No Philippine accuracy figure appears anywhere on this page" in text
    assert "Indonesian" in words(page("index.html"))


def test_each_reader_row_matches_the_scoreboard_it_came_from():
    """The comparison table is the easiest thing on the page to fake.

    Three readers measured hours apart, one of them resumed twice. A row once
    ended up labelled 7b while carrying the 3b numbers, because the eval wrote
    every model to the same file. So every row is checked against its own file.
    """
    readers = DATA["readers"]
    assert len(readers) >= 2, "a comparison of one is not a comparison"
    assert sum(bool(r["shipped"]) for r in readers) == 1, "exactly one default"
    assert len({r["n"] for r in readers}) == 1, "readers measured on different n"

    text = words(page("numbers.html"))
    for _, name, _ in build_site.READERS:
        board = json.loads((ROOT / "results" / name).read_text(encoding="utf-8"))["scoreboard"]
        wrong = round(board["arithmetic_only_any_field"]["silent_error_rate"] * board["n"])
        row = (rf"{re.escape(board['model'])}(?: the one TAB uses)? {board['totals_correct']} "
               rf"{board['arithmetic_only']['committed']} {wrong} {board['median_seconds']}\b")
        assert re.search(row, text), f"no row reading {row}"


def test_nothing_loads_from_anywhere_else():
    """Every figure is in the page, and every file it needs is beside it, so a
    blocked or dead host can't leave the page blank or claiming nothing."""
    for name in build_site.PAGES:
        text = page(name)
        assert "http://" not in text.replace("http://www.w3.org", "")
        loads = re.findall(r'<(?:script|img|source)[^>]*?\bsrc(?:set)?="([^"]+)"', text)
        loads += re.findall(r'<link[^>]*rel="(?:stylesheet|preload|icon)"[^>]*href="([^"]+)"', text)
        assert len(loads) > 3, "the pattern stopped finding files"
        for href in loads:
            assert (SITE / href.lstrip("/")).is_file(), f"{name} needs {href}"
        # The security policy in vercel.json blocks both of these. Structured
        # data is never run, so the policy lets it through.
        text = re.sub(r'<script type="application/ld\+json">.*?</script>', "", text)
        assert not re.search(r"<script(?![^>]*src=)|<style|\sstyle=|\son\w+=", text), name
    assert "fetch(" not in page("site.js")
    css = page("site.css")
    for href in re.findall(r"url\(\"?([^\")]+)", css):
        assert href.startswith("data:") or (SITE / href.lstrip("/")).is_file(), href
    assert "ui-monospace" in css and "system-ui" in css, "fonts need a fallback"


def test_search_engines_are_given_every_page_by_its_own_address():
    listed = re.findall(r"<loc>([^<]+)</loc>", (SITE / "sitemap.xml").read_text(encoding="utf-8"))
    own = [re.search(r'rel="canonical" href="([^"]+)"', page(name))[1] for name in build_site.PAGES]
    assert listed == own
    assert f"Sitemap: {build_site.SITE}/sitemap.xml" in (SITE / "robots.txt").read_text(encoding="utf-8")
    data = json.loads(re.search(r'ld\+json">(.*?)</script>', page("index.html"))[1])
    assert data["name"] == "TAB" and data["url"] == own[0]


def test_links_inside_the_site_lead_somewhere():
    ids = {name: set(re.findall(r'\bid="([^"]+)"', page(name))) for name in build_site.PAGES}
    pages = {"/": "index.html", "/numbers": "numbers.html", "/demo": "demo.html"}
    for name in build_site.PAGES:
        for href in re.findall(r'<a [^>]*href="([/#][^"]*)"', page(name)):
            path, _, anchor = href.partition("#")
            target = pages[path] if path else name
            assert not anchor or anchor in ids[target], f"{name}: {href}"


def test_the_demo_page_says_what_the_server_does():
    """Its limits are the server's own, and every example it offers exists."""
    text, script = page("demo.html"), page("demo.js")
    for name in re.findall(r'data-sample="([^"]+)"', text):
        assert (demo.SAMPLES / name).is_file(), name
    assert f"up to {demo.RATE_LIMIT} receipts a minute" in words(text)
    assert "up to 4 MB" in words(text)
    limit = "4 * 1024 * 1024"
    assert limit in script and limit in (ROOT / "api" / "index.py").read_text(encoding="utf-8")
    assert f"MAX_EDGE = {demo.DEMO_MAX_EDGE};" in script
    for kind in demo.ALLOWED_SUFFIXES:
        assert f'{kind}' in re.search(r'accept="([^"]+)"', text)[1].split(","), kind


def test_the_demo_on_your_own_computer_loads_nothing_from_outside():
    text = build_site.LOCAL_DEMO.read_text(encoding="utf-8")
    assert not re.findall(r'<[^>]+\ssrc=', text)
    loads = re.findall(r'<link[^>]*rel="(?:stylesheet|preload|icon)"[^>]*href="([^"]+)"', text)
    loads += re.findall(r'url\("?([^")]+)', text)
    assert len(loads) >= 3 and all(href.startswith("data:") for href in loads), loads
    assert 'href="/' not in text, "a link that only works on the website"


if __name__ == "__main__":
    passed = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            passed += 1
            print(f"  ok  {name}")
    print(f"\n{passed} checks passed")

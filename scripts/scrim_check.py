#!/usr/bin/env python3
"""scrim_check.py — fail any slide HTML whose gradient scrim covers the picture.

Usage:
  scrim_check.py <design.html> [<design.html> ...]
  scrim_check.py --selftest

Why: the 171a deck shipped with a top scrim running 0.95/0.94/0.93/0.88 alpha down 86%
of the canvas and a 330px bottom block at 0.95 — the pictures were buried under the
fade, and Franklin rejected it ("the fades being too much from the bottom"). Caps:
combined coverage <= 35% of height (unless a band is mostly transparent), any single
alpha <= 0.60, and no band segment at/above 0.60 spanning more than a quarter of it.

Exit 0 within caps, 1 over cap or unparseable, 2 selftest failure.
"""
import re, sys

SLIDE_H = 1350.0
ALPHA_MAX = 0.60
COVER_MAX = 0.35


def _bands(html):
    """Yield (kind, height_px, [(fraction, alpha), ...]) for every scrim div."""
    # the gradient value itself contains ')' inside each rgba(), so [^)]* stops at the
    # first colour. Capture the whole style attribute instead.
    for m in re.finditer(r'class="(scrim[^"]*)"[^>]*style="background:linear-gradient\((.*?)"', html, re.S):
        kind = m.group(1)
        grad = m.group(2)
        stops = [(float(f) / 100.0, float(a)) for a, f in
                 re.findall(r'rgba\([^)]*,\s*([0-9.]+)\)\s*([0-9.]+)%', grad)]
        if not stops:
            continue
        yield kind, grad, stops


def _heights(html):
    css = re.search(r'\.scrim[^{]*\{[^}]*\}', html)
    return {}


def check(html):
    """Return list of violations (empty = within caps)."""
    v = []
    if 'linear-gradient' not in html:
        return v
    # CSS heights per scrim class
    heights = {}
    for cls, h in re.findall(r'\.(scrim[\w-]*)\{[^}]*height:(\d+)px', html):
        heights[cls] = float(h)
    if not heights:
        # inline heights or the older single-class pattern: fall back to class rules
        for cls, h in re.findall(r'\.(scrim[\w-]*)[^}]*height:(\d+)px', html):
            heights.setdefault(cls, float(h))
    bands = list(_bands(html))
    covered = 0.0
    seen = set()
    for kind, grad, stops in bands:
        if kind in seen:
            continue
        seen.add(kind)
        h = heights.get(kind)
        if h is None:
            v.append(f"{kind}: no height rule found, cannot prove coverage")
            continue
        top_alpha = max(a for _, a in stops)
        if top_alpha > ALPHA_MAX:
            v.append(f"{kind}: alpha {top_alpha:.2f} > cap {ALPHA_MAX}")
        strong = sum((stops[i + 1][0] - stops[i][0]) for i in range(len(stops) - 1)
                     if max(stops[i][1], stops[i + 1][1]) >= ALPHA_MAX)
        if strong > 0.25:
            v.append(f"{kind}: alpha >= {ALPHA_MAX} over {strong:.0%} of band")
        # effective coverage: band fraction where the stronger endpoint exceeds 0.05
        eff = sum((stops[i + 1][0] - stops[i][0]) for i in range(len(stops) - 1)
                  if max(stops[i][1], stops[i + 1][1]) > 0.05)
        covered += (h / SLIDE_H) * eff
    if covered > COVER_MAX:
        v.append(f"scrims cover {covered:.0%} of height > cap {COVER_MAX:.0%}")
    return v


BAD = """<style>
.scrim-top{position:absolute;left:0;top:0;width:1080px;height:700px}
.scrim-bot{position:absolute;left:0;top:1020px;width:1080px;height:330px}
</style>
<div class="scrim-top" style="background:linear-gradient(to bottom,rgba(9,13,14,0.95) 0%,rgba(9,13,14,0.94) 30%,rgba(9,13,14,0.93) 52%,rgba(9,13,14,0.88) 70%,rgba(9,13,14,0.55) 86%,rgba(9,13,14,0) 100%)"></div>
<div class="scrim-bot" style="background:linear-gradient(to top,rgba(9,13,14,0) 0%,rgba(9,13,14,0.55) 16%,rgba(9,13,14,0.9) 45%,rgba(9,13,14,0.95) 100%)"></div>"""

GOOD = """<style>
.scrim-top{position:absolute;left:0;top:0;width:1080px;height:330px}
.scrim-bot{position:absolute;left:0;top:1210px;width:1080px;height:140px}
</style>
<div class="scrim-top" style="background:linear-gradient(to bottom,rgba(9,13,14,0.55) 0%,rgba(9,13,14,0.42) 55%,rgba(9,13,14,0) 100%)"></div>
<div class="scrim-bot" style="background:linear-gradient(to top,rgba(9,13,14,0) 0%,rgba(9,13,14,0.3) 55%,rgba(9,13,14,0.5) 100%)"></div>"""


def selftest():
    bad = check(BAD)
    good = check(GOOD)
    plain = check("<p>no scrims at all</p>")
    ok = bool(bad) and not good and not plain
    print("selftest:", "PASS" if ok else "FAIL")
    print("  over-cap deck violations:", len(bad), "| capped deck violations:", len(good),
          "| no-scrim violations:", len(plain))
    for b in bad:
        print("   -", b)
    return 0 if ok else 2


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--selftest":
        return selftest()
    if len(sys.argv) < 2:
        print("usage: scrim_check.py <design.html> [...]", file=sys.stderr)
        return 1
    rc = 0
    for f in sys.argv[1:]:
        try:
            html = open(f, encoding="utf-8").read()
        except OSError as e:
            print(f"{f}: cannot read ({e})")
            rc = 1
            continue
        v = check(html)
        if v:
            rc = 1
            print(f"{f}: OVER CAP")
            for x in v:
                print("   -", x)
        else:
            print(f"{f}: within caps")
    return rc


if __name__ == "__main__":
    sys.exit(main())

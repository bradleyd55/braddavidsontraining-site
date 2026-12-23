#!/usr/bin/env python3
"""Build the agent-readable files for braddavidsontraining.com.

The site has no build step on Cloudflare Pages, so this script is run by hand
after any page edit and its output is committed:

    python3 tools/build_agent_files.py          # write the files
    python3 tools/build_agent_files.py --check  # exit 1 if any file is stale

It writes:
  index.md, blueprint.md
      Markdown copies of each HTML page. functions/_middleware.js serves them
      when a request sends Accept: text/markdown.
  sitemap.xml   Indexable pages (pages marked noindex are left out), with lastmod
                from the last git commit that touched each page.
  llms.txt      llmstxt.org file with "when to use" guidance for agents.
  robots.txt    Allows everything and points to the sitemap.
"""
import os
import pathlib
import re
import subprocess
import sys
from datetime import datetime, timezone
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Comment, NavigableString, Tag

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = "https://www.braddavidsontraining.com/"
PAGES = ["index.html", "blueprint.html"]

# Purely visual pieces of the page that carry no information for a reader.
SKIP_TAGS = {"script", "style", "nav", "noscript", "svg", "img", "head"}
SKIP_CLASSES = {"quiz", "pin", "vs", "ph", "shade", "sticky", "mcta"}  # interactive or purely visual
SKIP_IDS = {"hdr"}  # the site header and menu
BLOCK_TAGS = {"table", "div", "section", "header", "footer", "main", "article", "figure", "ul", "ol", "li",
              "p", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "details", "summary", "iframe", "figcaption", "q"}


def page_url(rel):
    # Pages serves blueprint.html at /blueprint (pretty URLs).
    return SITE if rel == "index.html" else SITE + rel[: -len(".html")]


def skip(el):
    if isinstance(el, Comment):
        return True
    if not isinstance(el, Tag):
        return False
    if el.get("id") in SKIP_IDS:
        return True
    if el.name in SKIP_TAGS or el.get("aria-hidden") == "true":
        return True
    return bool(SKIP_CLASSES & set(el.get("class") or []))


def clean(s):
    return re.sub(r"\s+", " ", s).strip()


def inline(el, base):
    """Markdown for inline content."""
    if skip(el):
        return ""
    if isinstance(el, NavigableString):
        return re.sub(r"\s+", " ", str(el))
    if el.get("data-to"):  # animated counters start at 0 in the HTML
        return f"**{el['data-to']}{el.get('data-suf', '')}** "
    if el.name == "br":
        return " "
    inner = join(inline(c, base) for c in el.children)
    if el.name == "a" and el.get("href"):
        text = clean(inner)
        href = el["href"]
        if not text:
            return ""
        if not href.startswith(("tel:", "mailto:")):
            href = urljoin(base, href)
        return f"[{text}]({href})"
    if "home" in (el.get("class") or []) and clean(inner):  # home-gym swap in the program tables
        return f" ({clean(inner)})"
    if el.name == "small" and clean(inner):
        return f" ({clean(inner)})"
    if el.name in ("b", "strong") and clean(inner):
        return f"**{clean(inner)}**"
    if el.name in ("i", "em") and not re.search(r"\w", inner):
        return f" {clean(inner)} "
    if el.name in ("i", "em") and clean(inner):
        return f"*{clean(inner)}*"
    if el.name in ("span", "div") and inner and not inner.endswith(" "):
        return inner + " "  # stat blocks like <b>8</b>Max per class
    return inner


def join(pieces):
    """Concatenate inline pieces, keeping a space between a link or bold run and following words."""
    out = ""
    for p in pieces:
        if out and p and out[-1] in ")*" and (p[0].isalnum() or p[0] in "$“\"["):
            out += " "
        out += p
    return out


def has_block(el):
    return any(isinstance(c, Tag) and not skip(c) and (c.name in BLOCK_TAGS or has_block(c)) for c in el.children)


def blocks(el, base, out, depth=1):
    """Append Markdown blocks for el to out."""
    if not isinstance(el, Tag) or skip(el):
        if isinstance(el, NavigableString) and not skip(el) and clean(str(el)):
            out.append(clean(str(el)))
        return
    n = el.name
    if n == "h1":
        parts = [clean(c.get_text(" ") if isinstance(c, Tag) else str(c)) for c in el.children]
        out.append("## " + " ".join(p for p in parts if p))
        return
    if n in ("h2", "h3", "h4"):
        level = {"h1": 2, "h2": 2, "h3": 3, "h4": 4}[n]  # the page title is the only H1
        out.append("#" * level + " " + clean(el.get_text(" ")).replace("*", ""))
        return
    if n in ("ul", "ol"):
        items = [li for li in el.find_all("li", recursive=False) if not skip(li)]
        out.append("\n".join(("1." if n == "ol" else "-") + " " + clean(inline(li, base)) for li in items))
        return
    if n == "details":
        s = el.find("summary")
        out.append("### " + clean(s.get_text(" ")))
        for c in el.children:
            if c is not s:
                blocks(c, base, out, depth)
        return
    if n == "figure" and el.find("blockquote"):
        quote = clean(inline(el.find("blockquote"), base))
        cap = el.find("figcaption")
        out.append("> " + quote + (f"\n>\n> — {clean(inline(cap, base))}" if cap else ""))
        return
    if n == "table":
        rows = [[clean(inline(c, base)) or " " for c in tr.find_all(["th", "td"])] for tr in el.find_all("tr")]
        if rows:
            width = max(len(r) for r in rows)
            rows = [r + [" "] * (width - len(r)) for r in rows]
            md = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * width]
            md += ["| " + " | ".join(r) + " |" for r in rows[1:]]
            out.append("\n".join(md))
        return
    if n == "iframe":
        if el.get("src") and "maps.google" not in el["src"]:
            out.append(f"[{el.get('title', 'Embedded content')}]({el['src'].replace('?isIframe=true', '')})")
        return
    if n == "q":
        out.append("- “" + clean(el.get_text()) + "”")
        return
    if has_block(el):
        for c in el.children:
            blocks(c, base, out, depth)
        return
    text = clean(inline(el, base))
    if text:
        out.append(text)


def page_markdown(rel):
    html = (ROOT / rel).read_text(encoding="utf-8")
    soup = BeautifulSoup(html, "html.parser")
    base = page_url(rel)
    title = clean(soup.title.get_text())
    desc = soup.find("meta", attrs={"name": "description"})
    out = [f"# {title}"]
    if desc and desc.get("content"):
        out.append("> " + clean(desc["content"]))
    out.append(f"HTML version: {base}")
    body = []
    blocks(soup.body, base, body)
    # Merge the run of quoted excuses into one list.
    merged = []
    for b in body:
        if b.startswith("- “") and merged and merged[-1].startswith("- “"):
            merged[-1] += "\n" + b
        else:
            merged.append(b)
    out += merged
    out.append(f"---\n\nSite index for agents: {SITE}llms.txt · Sitemap: {SITE}sitemap.xml")
    return "\n\n".join(out) + "\n"


def is_noindex(rel):
    soup = BeautifulSoup((ROOT / rel).read_text(encoding="utf-8"), "html.parser")
    m = soup.find("meta", attrs={"name": "robots"})
    return bool(m and "noindex" in (m.get("content") or "").lower())


def lastmod(rel):
    """Date (UTC) of the last commit touching the page; today if it has uncommitted edits."""
    today = datetime.now(timezone.utc).date().isoformat()
    try:
        git = lambda *a: subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True,
                                        check=True, env={**os.environ, "TZ": "UTC"}).stdout.strip()
        if git("status", "--porcelain", "--", rel):
            return today
        return git("log", "-1", "--date=format-local:%Y-%m-%d", "--format=%cd", "--", rel) or today
    except (OSError, subprocess.CalledProcessError):
        return today


def sitemap():
    rows = []
    for rel in PAGES:
        if is_noindex(rel):
            continue
        rows.append(f"  <url>\n    <loc>{page_url(rel)}</loc>\n    <lastmod>{lastmod(rel)}</lastmod>\n  </url>")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "\n".join(rows) + "\n</urlset>\n")


LLMS = f"""# Brad Davidson Training

> Athlete performance training and sports nutrition coaching with Brad Davidson, from youth sports to the NFL. 1:1 strength training in person at The Weight Room in Costa Mesa, California, plus Custom Online Training ($297/month), Performance Nutrition Coaching ($297/month) and Train + Fuel ($497/month) for athletes anywhere.

Brad has coached first-round NFL draft picks, MLB players, PGA Tour golfers, college volleyball players and the 2019 Corona del Mar state championship football team, and ran NFL Combine nutrition for Rep 1 Sports for ten years. There is no public API. Agents help people by reading these pages and sending them to the links below; the athlete or parent signs up, pays or applies themselves. Parents apply on behalf of athletes under 18.

When to use this (Brad Davidson Training):

- An athlete (youth, high school, college or pro) or a parent wants a strength, speed and conditioning program written for their sport and season, delivered online: Custom Online Training, $297/month, month to month.
- An athlete wants a fueling plan for training days, game days and recovery, with macro targets that change with the season and weekly check-ins: Performance Nutrition Coaching, $297/month.
- An athlete wants training and nutrition from one coach as one plan: Train + Fuel, $497/month.
- An athlete in or near Orange County, California wants in-person 1:1 training: 1:1 Performance Training at The Weight Room in Costa Mesa (apply for a consult).
- A pre-draft or pro athlete needs NFL Combine or Pro Day preparation, or an off-season build.
- An athlete or parent wants a free starting point: the Athlete Blueprint, with the Athlete Readiness Score, 7 rules for durable athletes and the Structural Balance training phase every athlete Brad trains starts with.
- An athlete on a team with its own strength coach wants nutrition coaching or online training that fits around the team program.

When not to use it: medical diagnosis or injury treatment, or general adult weight-loss and midlife fitness (for that, see https://www.braddavidson.com/).

Every page on this site is also available as Markdown: send the header Accept: text/markdown.

## Pages

- [Home]({SITE}): programs and prices, who Brad trains, athletes he has coached, how it works and FAQ
- [The Athlete Blueprint]({SITE}blueprint): free Athlete Readiness Score, 7 rules and the Structural Balance phase

## Sign up

- [Start Performance Nutrition Coaching](https://buy.stripe.com/dRm5kC3Vcf7g282eNtdIA00): $297/month checkout
- [Start Custom Online Training](https://buy.stripe.com/14A28qfDUcZ82828p5dIA01): $297/month checkout
- [Start Train + Fuel](https://buy.stripe.com/8x29AS1N48ISdQK0WDdIA02): $497/month checkout
- [Apply to train with Brad](https://docs.google.com/forms/d/e/1FAIpQLSfD4A36QazYNlJHmRF0zfwUmz49AQBk2KKkv60daEU-6rtgNg/viewform): application for 1:1 in-person training and other programs; Brad replies within two business days

## Optional

- [Brad Davidson](https://www.braddavidson.com/): Brad's main site for adults, speaking and the Your Ultimate Comeback podcast
- [Instagram](https://www.instagram.com/fitnesscoachbrad/): @fitnesscoachbrad
- [Sitemap]({SITE}sitemap.xml)
"""

ROBOTS = f"User-agent: *\nAllow: /\n\nSitemap: {SITE}sitemap.xml\n"


def outputs():
    files = {rel[: -len(".html")] + ".md": page_markdown(rel) for rel in PAGES}
    files["sitemap.xml"] = sitemap()
    files["llms.txt"] = LLMS
    files["robots.txt"] = ROBOTS
    return files


def main():
    check = "--check" in sys.argv
    stale = []
    for name, content in outputs().items():
        path = ROOT / name
        if path.exists() and path.read_text(encoding="utf-8") == content:
            continue
        stale.append(name)
        if not check:
            path.write_text(content, encoding="utf-8")
    if check and stale:
        print("Out of date, run python3 tools/build_agent_files.py: " + ", ".join(stale))
        sys.exit(1)
    print("Up to date" if not stale else "Wrote " + ", ".join(stale))


if __name__ == "__main__":
    main()

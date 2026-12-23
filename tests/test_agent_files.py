"""Run: python3 -m unittest discover tests"""
import json
import pathlib
import re
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET

from bs4 import BeautifulSoup

ROOT = pathlib.Path(__file__).resolve().parent.parent
NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
SITE = "https://www.braddavidsontraining.com/"
PAGES = {"index.html": "index.md", "blueprint.html": "blueprint.md"}


class AgentFiles(unittest.TestCase):
    def test_generated_files_are_current(self):
        r = subprocess.run([sys.executable, "tools/build_agent_files.py", "--check"], cwd=ROOT,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_sitemap(self):
        root = ET.parse(ROOT / "sitemap.xml").getroot()
        self.assertEqual(root.tag, NS + "urlset")
        self.assertEqual([u.find(NS + "loc").text for u in root], [SITE, SITE + "blueprint"])
        for u in root:
            self.assertRegex(u.find(NS + "lastmod").text, r"^\d{4}-\d{2}-\d{2}$")

    def test_robots_points_to_sitemap(self):
        self.assertIn("Sitemap: " + SITE + "sitemap.xml", (ROOT / "robots.txt").read_text())

    def test_llms_txt_format(self):
        text = (ROOT / "llms.txt").read_text()
        lines = text.splitlines()
        self.assertEqual(lines[0], "# Brad Davidson Training")
        self.assertTrue(lines[2].startswith("> "))
        self.assertIn("When to use this", text)
        head = text.split("\n## ")[0]
        self.assertEqual(len(re.findall(r"^#", head, re.M)), 1)  # only the H1 before the first H2
        for section in text.split("\n## ")[1:]:
            for line in section.splitlines()[1:]:
                if line.strip():
                    self.assertRegex(line, r"^- \[[^\]]+\]\(https://[^)]+\)(: .+)?$")

    def test_markdown_pages(self):
        for html, md in PAGES.items():
            text = (ROOT / md).read_text()
            self.assertTrue(text.startswith("# "), md)
            self.assertNotIn("<!--", text)
        self.assertIn("| Custom training program |", (ROOT / "index.md").read_text())

    def test_html_links_markdown_alternate(self):
        for html, md in PAGES.items():
            self.assertIn(f'<link rel="alternate" type="text/markdown" href="/{md}">', (ROOT / html).read_text(), html)

    def test_heading_levels_never_skip(self):
        for html in PAGES:
            soup = BeautifulSoup((ROOT / html).read_text(), "html.parser")
            for s in soup(["script", "template"]):
                s.decompose()
            levels = [int(h.name[1]) for h in soup.find_all(re.compile(r"^h[1-6]$"))]
            self.assertEqual(levels.count(1), 1, html)
            for prev, cur in zip(levels, levels[1:]):
                self.assertLessEqual(cur, prev + 1, f"{html}: h{prev} followed by h{cur}")

    def test_homepage_json_ld(self):
        html = (ROOT / "index.html").read_text()
        data = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S).group(1))
        self.assertEqual(data["@type"], "LocalBusiness")
        self.assertEqual(data["name"], "Brad Davidson Training")
        self.assertEqual(data["url"], SITE)
        self.assertGreater(len(data["description"]), 50)
        self.assertEqual(data["founder"]["name"], "Brad Davidson")
        names = [o["name"] for o in data["makesOffer"]]
        for n in names:  # every offer name appears on the page
            self.assertIn(n, BeautifulSoup(html, "html.parser").get_text())
        self.assertIn('<meta name="keywords"', html)

    def test_404_page(self):
        html = (ROOT / "404.html").read_text()
        self.assertIn('name="robots" content="noindex"', html)
        self.assertIn('src="/assets/', html)


if __name__ == "__main__":
    unittest.main()

# Brad Davidson Training

Athlete performance coaching site for www.braddavidsontraining.com (youth to pro): 1:1 training in Costa Mesa, Performance Nutrition Coaching ($297/mo), Custom Online Training ($297/mo) and Train + Fuel ($497/mo).

- Static site: `index.html` + `assets/`. No build step.
- Hosted on GitHub Pages (Settings → Pages → Branch: main, root). `CNAME` sets the custom domain.
- Apply form opens the visitor's email app, addressed to Brad@BradDavidson.com.
- Source of truth for edits: this repo. (The copy in Brad's vault, `OUTPUTS/05 Marketing & Content/Website - Athletes/`, is an older Dec 2 snapshot.)

## Agent-readable files

- `index.md`, `blueprint.md`, `llms.txt`, `sitemap.xml` and `robots.txt` are built by `tools/build_agent_files.py`. After editing a page, run `python3 tools/build_agent_files.py` and commit the output.
- `functions/_middleware.js` (Cloudflare Pages only) serves the `.md` copy when a request asks for `Accept: text/markdown`, adds `Vary: Accept`, and gives agents a Markdown 404. `404.html` is the 404 page for people.
- Tests: `python3 -m unittest discover tests` and `node --test tests/middleware.test.mjs`.

// Cloudflare Pages middleware for braddavidsontraining.com.
//
// 1. Markdown content negotiation: a GET/HEAD that prefers text/markdown in its
//    Accept header gets the page's Markdown copy (a .md file beside each .html
//    page, built by tools/build_agent_files.py) with
//    Content-Type: text/markdown and Vary: Accept. Browsers keep getting HTML.
//    Pages are flat files (blueprint.html is served at /blueprint), so the
//    Markdown copy of /blueprint is /blueprint.md.
// 2. 404s: unknown paths keep their HTTP 404 (Pages serves 404.html for them).
//    Agents that ask for Markdown get a Markdown error body instead.
// 3. Repo-only folders (tools/, tests/, functions/) are never served.

const SITE = 'https://www.braddavidsontraining.com';
const PRIVATE = /^\/(tools|tests|functions|node_modules)(\/|$)|^\/(package(-lock)?\.json|\.gitignore)$/;
const MD_TYPE = 'text/markdown; charset=utf-8';
export const AGENT_LINKS = '</sitemap.xml>; rel="sitemap"; type="application/xml", </llms.txt>; rel="describedby"; type="text/plain"';

// Returns true when the Accept header ranks text/markdown above text/html.
export function prefersMarkdown(accept) {
  if (!accept) return false;
  let md = -1, html = -1, mdPos = -1, htmlPos = -1;
  accept.split(',').forEach((part, i) => {
    const [type, ...params] = part.trim().toLowerCase().split(';').map(s => s.trim());
    let q = 1;
    for (const p of params) if (p.startsWith('q=')) { const v = parseFloat(p.slice(2)); q = Number.isNaN(v) ? 0 : v; }
    if (type === 'text/markdown' || type === 'text/x-markdown') { if (q > md) { md = q; mdPos = i; } }
    else if (type === 'text/html' || type === 'application/xhtml+xml') { if (q > html) { html = q; htmlPos = i; } }
  });
  if (md <= 0) return false;
  if (html < 0) return true;
  return md > html || (md === html && mdPos < htmlPos);
}

// Markdown file for a page path, or null when the path isn't a page.
export function markdownPath(pathname) {
  if (pathname === '/' || pathname === '/index.html') return '/index.md';
  if (pathname.endsWith('.md')) return pathname;
  let p = pathname.replace(/\/+$/, '');
  if (p.endsWith('.html')) p = p.slice(0, -5);
  const last = p.split('/').pop();
  if (!last || last.includes('.')) return null; // an asset such as /assets/site.css
  return p + '.md';
}

export function notFoundMarkdown(pathname) {
  return `# 404: Page not found

There is no page at \`${pathname}\` on braddavidsontraining.com.

Brad Davidson Training is athlete performance training and sports nutrition coaching, from youth sports to the NFL. To find what you need:

- Home page with programs and prices: ${SITE}/ (also available as Markdown with Accept: text/markdown)
- Guide for AI agents: ${SITE}/llms.txt
- Sitemap: ${SITE}/sitemap.xml
- Free Athlete Blueprint: ${SITE}/blueprint
`;
}

function markdownResponse(body, status, method) {
  return new Response(method === 'HEAD' ? null : body, {
    status,
    headers: {
      'Content-Type': MD_TYPE,
      'Vary': 'Accept',
      'Cache-Control': 'public, max-age=300',
      'X-Robots-Tag': 'noindex',
    },
  });
}

function addVary(res) {
  const type = res.headers.get('Content-Type') || '';
  if (!type.includes('text/html')) return res;
  const out = new Response(res.body, res);
  const vary = out.headers.get('Vary');
  if (!vary || !/\baccept\b/i.test(vary)) out.headers.set('Vary', vary ? `${vary}, Accept` : 'Accept');
  // Point agents at the machine-readable files from every page.
  if (!out.headers.has('Link')) out.headers.set('Link', AGENT_LINKS);
  return out;
}

export async function onRequest({ request, env, next }) {
  const url = new URL(request.url);
  const method = request.method;
  const wantsMd = (method === 'GET' || method === 'HEAD') && prefersMarkdown(request.headers.get('Accept'));

  if (PRIVATE.test(url.pathname)) {
    if (wantsMd) return markdownResponse(notFoundMarkdown(url.pathname), 404, method);
    const page = await env.ASSETS.fetch(new URL('/404.html', url));
    return addVary(new Response(page.body, { status: 404, headers: page.headers }));
  }

  if (wantsMd) {
    const mdPath = markdownPath(url.pathname);
    if (mdPath) {
      const asset = await env.ASSETS.fetch(new URL(mdPath, url));
      const type = asset.headers.get('Content-Type') || '';
      if (asset.status === 200 && !type.includes('text/html')) {
        return markdownResponse(await asset.text(), 200, method);
      }
    }
  }

  const res = await next();
  if (wantsMd && (res.status === 404 || res.status === 410)) {
    return markdownResponse(notFoundMarkdown(url.pathname), res.status, method);
  }
  if (url.pathname.endsWith('.md') && res.status === 200) {
    // Direct .md URLs: serve as Markdown, not the generic type Pages guesses.
    const out = new Response(res.body, res);
    out.headers.set('Content-Type', MD_TYPE);
    return out;
  }
  return addVary(res);
}

// Run: node --test tests/middleware.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { onRequest, prefersMarkdown, markdownPath, AGENT_LINKS } from '../functions/_middleware.js';

// A fake Pages environment: ASSETS serves `files`, next() mimics Pages static serving
// (known file -> 200, unknown path -> 404.html with status 404).
const files = {
  '/index.html': ['<!doctype html><title>Home</title>', 'text/html; charset=utf-8'],
  '/index.md': ['# The Weight Room\n\nHome page in Markdown.\n', 'text/markdown'],
  '/blueprint.html': ['<!doctype html><title>Blueprint</title>', 'text/html; charset=utf-8'],
  '/blueprint.md': ['# The Athlete Blueprint\n', 'text/markdown'],
  '/404.html': ['<!doctype html><title>Page not found</title>', 'text/html; charset=utf-8'],
  '/assets/site.css': ['body{}', 'text/css'],
  '/llms.txt': ['# The Weight Room\n', 'text/plain'],
};
function serve(pathname) {
  let p = pathname;
  if (p.endsWith('/')) p += 'index.html';
  const f = files[p] || files[p + '.html'];  // Pages pretty URLs: /blueprint -> blueprint.html
  if (f) return new Response(f[0], { status: 200, headers: { 'Content-Type': f[1] } });
  const nf = files['/404.html'];
  return new Response(nf[0], { status: 404, headers: { 'Content-Type': nf[1] } });
}
const env = { ASSETS: { fetch: async u => serve(new URL(u).pathname) } };
async function call(path, accept, method = 'GET') {
  const request = new Request('https://www.braddavidsontraining.com' + path, { method, headers: accept ? { Accept: accept } : {} });
  return onRequest({ request, env, next: async () => serve(new URL(request.url).pathname) });
}

test('prefersMarkdown ranks by q-value and order', () => {
  assert.equal(prefersMarkdown('text/markdown'), true);
  assert.equal(prefersMarkdown('text/markdown, text/html;q=0.9'), true);
  assert.equal(prefersMarkdown('text/html, text/markdown;q=0.5'), false);
  assert.equal(prefersMarkdown('text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8'), false);
  assert.equal(prefersMarkdown('text/markdown;q=0'), false);
  assert.equal(prefersMarkdown('*/*'), false);
  assert.equal(prefersMarkdown(null), false);
});

test('markdownPath maps pages and ignores assets', () => {
  assert.equal(markdownPath('/'), '/index.md');
  assert.equal(markdownPath('/index.html'), '/index.md');
  assert.equal(markdownPath('/blueprint'), '/blueprint.md');
  assert.equal(markdownPath('/blueprint/'), '/blueprint.md');
  assert.equal(markdownPath('/blueprint.html'), '/blueprint.md');
  assert.equal(markdownPath('/assets/site.css'), null);
});

test('homepage returns Markdown for Accept: text/markdown', async () => {
  const r = await call('/', 'text/markdown');
  assert.equal(r.status, 200);
  assert.match(r.headers.get('Content-Type'), /^text\/markdown/);
  assert.match(r.headers.get('Vary'), /Accept/);
  assert.match(await r.text(), /^# The Weight Room/);
});

test('homepage still returns HTML for browsers, with Vary: Accept', async () => {
  const r = await call('/', 'text/html,application/xhtml+xml,*/*;q=0.8');
  assert.equal(r.status, 200);
  assert.match(r.headers.get('Content-Type'), /^text\/html/);
  assert.match(r.headers.get('Vary'), /Accept/);
  assert.match(await r.text(), /<title>Home/);
  assert.equal(r.headers.get('Link'), AGENT_LINKS);
  assert.match(AGENT_LINKS, /<\/sitemap\.xml>; rel="sitemap"/);
  assert.match(AGENT_LINKS, /<\/llms\.txt>; rel="describedby"/);
});

test('subpage returns its Markdown', async () => {
  const r = await call('/blueprint', 'text/markdown');
  assert.equal(r.status, 200);
  assert.equal(r.headers.get('Vary'), 'Accept');
  assert.equal(await r.text(), '# The Athlete Blueprint\n');
});

test('HEAD with Markdown accept has headers and no body', async () => {
  const r = await call('/', 'text/markdown', 'HEAD');
  assert.equal(r.status, 200);
  assert.match(r.headers.get('Content-Type'), /^text\/markdown/);
  assert.equal(await r.text(), '');
});

test('unknown path is a real 404 with a Markdown body for agents', async () => {
  const r = await call('/some-path-that-does-not-exist', 'text/markdown');
  assert.equal(r.status, 404);
  assert.match(r.headers.get('Content-Type'), /^text\/markdown/);
  const body = await r.text();
  assert.ok(body.length >= 20);
  assert.match(body, /llms\.txt/);
  assert.match(body, /sitemap\.xml/);
});

test('unknown path is a real 404 with the HTML page for browsers', async () => {
  const r = await call('/some-path-that-does-not-exist', 'text/html');
  assert.equal(r.status, 404);
  assert.match(r.headers.get('Content-Type'), /^text\/html/);
  assert.match(await r.text(), /Page not found/);
});

test('assets are untouched', async () => {
  const r = await call('/assets/site.css', 'text/markdown');
  assert.equal(r.status, 200);
  assert.equal(r.headers.get('Content-Type'), 'text/css');
  assert.equal(r.headers.get('Vary'), null);
});

test('direct .md URLs are served as text/markdown', async () => {
  const r = await call('/index.md', '*/*');
  assert.equal(r.status, 200);
  assert.match(r.headers.get('Content-Type'), /^text\/markdown/);
});

test('repo-only folders are not served', async () => {
  for (const p of ['/tools/build_agent_files.py', '/tests/middleware.test.mjs', '/functions/_middleware.js']) {
    const r = await call(p, 'text/html');
    assert.equal(r.status, 404, p);
  }
});

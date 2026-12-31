/**
 * Tries every PDF of a folder in a phone-sized viewer both ways round, and as a narrow page built from its tags.
 *
 *   node e2e/a11y/pdf_layout/run.mjs <folder of PDFs> <out folder>
 *
 * Writes <out>/layout.json, and for each PDF the narrow page as pictures. e2e/a11y/tools/pdf_layout.py reads them.
 */
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';

// The spacing the web pages are tried with (WCAG 1.4.12)
import { TEXT_SPACING } from '../checks.js';

const require = createRequire(path.join(import.meta.dirname, '../../package.json'));
const { chromium, devices } = require('@playwright/test');
const PDFJS = path.dirname(require.resolve('pdfjs-dist/package.json'));
export const PDFJS_VERSION = require('pdfjs-dist/package.json').version;

const PORTRAIT = { width: 390, height: 844 };
const LANDSCAPE = { width: 844, height: 390 };
const NARROW = { width: 320, height: 256 }; // 1280 x 1024 at 400% zoom
const ORIGIN = 'http://pdf.test';

const REFLOW_STYLE = `body{font:16px/1.4 Arial,Helvetica,sans-serif;margin:0;padding:8px;overflow-wrap:break-word}
h1{font-size:1.5em}h2{font-size:1.25em}h3,h4,h5,h6{font-size:1.1em}img{max-width:100%;height:auto}
.data-table{overflow-x:auto}table{border-collapse:collapse}th,td{border:1px solid #767676;padding:2px 4px;text-align:left;vertical-align:top}
caption{text-align:left;font-weight:bold}[data-role=LBody]{display:inline}td p,th p{margin:0}`;
const VIEW_PAGE = `<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="stylesheet" href="/pdfjs/legacy/web/pdf_viewer.css"><style>body{margin:0}#container{position:absolute;inset:0;overflow:auto}
.pdfViewer .page{margin:0 auto 8px;border:0}</style><div id="container"><div id="viewer" class="pdfViewer"></div></div>`;

async function serve(context, folder) {
  await context.route(`${ORIGIN}/**`, (route) => {
    const name = decodeURIComponent(new URL(route.request().url()).pathname);
    if (name === '/view.html') return route.fulfill({ contentType: 'text/html', body: VIEW_PAGE });
    if (name === '/reflow.html') {
      return route.fulfill({
        contentType: 'text/html',
        body: `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>${REFLOW_STYLE}</style><main id="page"></main>`,
      });
    }
    const file = name.startsWith('/pdfjs/') ? path.join(PDFJS, name.slice(7)) : name.startsWith('/files/') ? path.join(folder, name.slice(7)) : path.join(import.meta.dirname, name.slice(1));
    const types = { '.mjs': 'text/javascript', '.js': 'text/javascript', '.css': 'text/css', '.pdf': 'application/pdf', '.wasm': 'application/wasm' };
    return fs.existsSync(file) ? route.fulfill({ path: file, contentType: types[path.extname(file)] ?? 'application/octet-stream' }) : route.fulfill({ status: 404 });
  });
}

/** What is wrong with what the viewer showed in one orientation. */
function viewFaults(name, seen) {
  const faults = [];
  if (seen.pages.length !== seen.count) faults.push(`${name}: ${seen.pages.length} of ${seen.count} pages shown`);
  if (seen.scrollWidth > seen.width + 1) faults.push(`${name}: the viewer scrolls sideways`);
  seen.pages.forEach((p, i) => {
    if (p.right > seen.width + 1 || p.left < -1) faults.push(`${name}: page ${i + 1} is wider than the screen`);
    if (p.outside) faults.push(`${name}: page ${i + 1} has ${p.outside} pieces of text off the screen`);
  });
  return faults;
}

/** Turns the screen from upright to sideways and back with the file open. `pinned` is the planted fault. */
async function orientation(browser, folder, file, out, pinned = false) {
  const context = await browser.newContext({ ...devices['iPhone 13'], viewport: PORTRAIT, deviceScaleFactor: 1 });
  await serve(context, folder);
  const page = await context.newPage();
  await page.goto(`${ORIGIN}/view.html`);
  // The planted fault: a layout that stays as wide as a sideways screen, whichever way the screen is held
  if (pinned) await page.addStyleTag({ content: `#container{width:${LANDSCAPE.width}px}` });
  await page.evaluate(async (url) => (await import('/view.js')).show(url), `/files/${encodeURIComponent(file)}`);
  const seen = [];
  for (const [name, size] of [['upright', PORTRAIT], ['sideways', LANDSCAPE], ['upright again', PORTRAIT]]) {
    await page.setViewportSize(size);
    await page.waitForTimeout(150);
    const measured = await page.evaluate((width) => window.measure(width), size.width);
    await page.evaluate(() => { document.getElementById('container').scrollTop = 0; });
    await page.waitForTimeout(100);
    if (out && name !== 'upright again') await page.screenshot({ path: path.join(out, `${name}.png`) });
    seen.push([name, measured]);
  }
  await context.close();
  const faults = seen.flatMap(([name, m]) => viewFaults(name, m));
  const words = seen.map(([, m]) => m.pages.map((p) => p.words).join(''));
  if (new Set(words).size > 1) faults.push('The words shown change with the way the screen is held');
  return faults;
}

const flat = (text) => text.normalize('NFKC').replace(/\s+/g, ' ').trim();
const PAGE_NUMBER = /^(page\s*)?\d+(\s*(of|\/)\s*\d+)?$/i;

/** The page built from the tags, in a window 320 CSS px wide. */
async function reflow(browser, folder, file, out) {
  const context = await browser.newContext({ viewport: NARROW, deviceScaleFactor: 1.5 });
  await serve(context, folder);
  const page = await context.newPage();
  await page.goto(`${ORIGIN}/reflow.html`);
  const made = await page.evaluate(async (url) => (await import('/derive.js')).derive(url, document.getElementById('page')), `/files/${encodeURIComponent(file)}`);
  await page.evaluate(() => Promise.all([...document.images].map((i) => i.decode().catch(() => {}))));
  const shown = await page.evaluate(() => {
    const limit = window.innerWidth + 1;
    const wide = [];
    for (const element of document.querySelectorAll('#page *')) {
      const box = element.getBoundingClientRect();
      const inTable = element.closest('.data-table');
      // A table of data may scroll sideways in its own box. A single cell of one may not be wider than the window.
      // A caption's box is as wide as its table, so it is its words that are measured.
      let width = box.width;
      if (element.tagName === 'CAPTION') {
        const range = document.createRange();
        range.selectNodeContents(element);
        width = Math.max(0, ...[...range.getClientRects()].map((r) => r.right - box.left));
      }
      if (inTable ? /^(TD|TH|CAPTION)$/.test(element.tagName) && width > limit : box.right > limit) {
        wide.push(`${element.dataset.role ?? element.tagName}: ${element.textContent.replace(/\s+/g, ' ').slice(0, 60)}`);
      }
    }
    return { wide: wide.slice(0, 5), scrollWidth: document.documentElement.scrollWidth, text: document.getElementById('page').innerText, height: document.documentElement.scrollHeight };
  });
  const faults = [];
  if (shown.scrollWidth > NARROW.width) faults.push(`The page scrolls sideways: ${shown.scrollWidth} px in a ${NARROW.width} px window`);
  faults.push(...shown.wide.map((w) => `Wider than the window: ${w}`));
  // Words the tags hold must all be on the page. Spaces are dropped: where lines break differs.
  const onPage = flat(shown.text).replace(/\s/g, '').toLowerCase();
  const gone = made.tagged.filter((t) => !onPage.includes(flat(t).replace(/\s/g, '').toLowerCase()));
  faults.push(...gone.slice(0, 5).map((t) => `Tagged words that are not on the narrow page: ${flat(t).slice(0, 60)}`));
  // Words outside the tags are lost in reflow, unless they are page numbers or are said in the tags too.
  const lost = made.loose.filter(({ words, picture }) => picture || (!PAGE_NUMBER.test(flat(words)) && !onPage.includes(flat(words).replace(/\s/g, '').toLowerCase())));
  faults.push(...lost.map(({ page: n, words }) => `Lost when reflowed (page ${n}, not in the tags): ${flat(words).slice(0, 100)}`));
  faults.push(...made.misplaced.map(({ page: n, alt }) => `Picture lost when reflowed (page ${n}): the box its tag declares is not where it is drawn: ${alt.slice(0, 60)}`));
  faults.push(...made.unknown.map((role) => `A tag this tool does not know: ${role}`));

  // The web test's wider spacing, on the narrow page: it must still not scroll sideways or cut words off.
  const style = await page.addStyleTag({ content: TEXT_SPACING });
  const spaced = await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    cut: [...document.querySelectorAll('#page *')].filter((el) => {
      const s = getComputedStyle(el);
      return (/hidden|clip/.test(s.overflowX) && el.scrollWidth > el.clientWidth + 2) || (/hidden|clip/.test(s.overflowY) && el.scrollHeight > el.clientHeight + 2);
    }).length,
  }));
  await style.evaluate((el) => el.remove());
  if (spaced.scrollWidth > NARROW.width && shown.scrollWidth <= NARROW.width) faults.push(`With wider text spacing the page scrolls sideways: ${spaced.scrollWidth} px`);
  if (spaced.cut) faults.push(`With wider text spacing ${spaced.cut} boxes cut their words off`);

  fs.writeFileSync(path.join(out, 'reflow.txt'), shown.text);
  const tall = 1200;
  await page.setViewportSize({ width: NARROW.width, height: Math.min(tall, Math.max(shown.height, NARROW.height)) });
  const height = await page.evaluate(() => document.documentElement.scrollHeight);
  const pictures = [];
  for (let top = 0, n = 1; top < height; top += tall, n += 1) {
    pictures.push(`reflow-${String(n).padStart(2, '0')}.png`);
    await page.screenshot({ path: path.join(out, pictures.at(-1)), fullPage: true, clip: { x: 0, y: top, width: NARROW.width, height: Math.min(tall, height - top) } });
  }
  await context.close();
  return { faults, pictures };
}

async function main([folder, out]) {
  if (!folder || !out) throw new Error('usage: node e2e/a11y/pdf_layout/run.mjs <folder of PDFs> <out folder>');
  const files = fs.readdirSync(folder).filter((f) => f.endsWith('.pdf')).sort();
  if (!files.length) throw new Error(`No PDFs in ${folder}`);
  const browser = await chromium.launch();
  const results = {};
  for (const file of files) {
    const into = path.join(out, path.basename(file, '.pdf'));
    fs.rmSync(into, { recursive: true, force: true });
    fs.mkdirSync(into, { recursive: true });
    results[file] = { orientation: await orientation(browser, path.resolve(folder), file, into), reflow: await reflow(browser, path.resolve(folder), file, into) };
    const said = [...results[file].orientation, ...results[file].reflow.faults];
    console.log(`${said.length ? 'FAIL' : 'ok  '} ${file}${said.map((s) => `\n       ${s}`).join('')}`);
  }
  // The viewer measurements must be able to fail: the same file in a layout pinned to one orientation
  const pinned = await orientation(browser, path.resolve(folder), files[0], null, true);
  console.log(`Planted pinned layout: ${pinned.length ? 'found' : 'MISSED'} (${pinned[0] ?? ''})`);
  await browser.close();
  const viewer = `PDF.js ${PDFJS_VERSION} in Chromium ${browser.version()}`;
  fs.writeFileSync(path.join(out, 'layout.json'), `${JSON.stringify({ viewer, pinned_layout_found: pinned.length > 0, files: results }, null, 1)}\n`);
}

await main(process.argv.slice(2));

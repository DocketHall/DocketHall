// Records the computed style of every element on a set of screens, so a styling refactor can be shown to change nothing.
//
//   SNAP_URL=http://localhost:8111 SNAP_USER=admin SNAP_PASSWORD=... node scripts/style-snapshot.mjs before.json
//   # deploy the change, then
//   ... node scripts/style-snapshot.mjs after.json
//   node scripts/style-snapshot.mjs --compare before.json after.json
//
// Run it against a throwaway site with sample data, never a real city: it signs in and presses buttons.
// Needs Google Chrome. Elements marked data-sx="..." are listed, to show which converted ones a run reached.
import { readFile, writeFile } from 'node:fs/promises';
import { chromium } from 'playwright-core';

// SNAP_PUBLIC and SNAP_STAFF, comma-separated addresses, replace these lists; SNAP_BUTTONS=0 presses nothing.
const listed = (name, otherwise) => process.env[name]?.split(',') || otherwise;
const PUBLIC = listed('SNAP_PUBLIC', ['/notices', '/blog', '/directory', '/forms', '/pages']);
const STAFF = listed('SNAP_STAFF', [
  '/app/blog-manage', '/app/blog-manage/categories', '/app/blog-manage/comments', '/app/blog-manage/settings',
  '/app/notices-manage', '/app/directory-manage', '/app/directory-manage/boards', '/app/directory-manage/faqs',
  '/app/directory-manage/resources', '/app/directory-manage/locations',
  '/app/pages-manage', '/app/forms-manage',
]);
const WIDTHS = [1200, 390];
// Every button is pressed, one at a time from a fresh page, except those that save, send or remove.
const NEVER = /delete|remove|save|publish|send|submit|sign out|log ?out|archive|approve|reject|seed|import/i;
const BUTTONS = 'main button:visible, main summary:visible';

async function compare(first, second) {
  const [a, b] = await Promise.all([first, second].map(async (f) => JSON.parse(await readFile(f, 'utf8'))));
  let differences = 0;
  const expand = (file, state) => Object.fromEntries(Object.entries(file.states[state] || {}).map(([path, n]) => [path, file.styles[n]]));
  for (const state of new Set([...Object.keys(a.states), ...Object.keys(b.states)])) {
    const before = expand(a, state);
    const after = expand(b, state);
    for (const path of new Set([...Object.keys(before), ...Object.keys(after)])) {
      if (before[path] === after[path]) continue;
      differences += 1;
      if (differences > 25) continue;
      const old = new Set((before[path] || '').split(';'));
      const changed = (after[path] || '(element gone)').split(';').filter((d) => !old.has(d));
      console.log(`${state}\n  ${path}\n  ${before[path] ? changed.slice(0, 8).join('; ') : '(new element)'}`);
    }
  }
  console.log(`${Object.keys(a.states).length} and ${Object.keys(b.states).length} states, ${differences} differences`);
  process.exit(differences ? 1 : 0);
}

const read = () => {
  const styles = {};
  const walk = (element, path) => {
    const computed = getComputedStyle(element);
    styles[path] = Array.from(computed).filter((p) => !p.startsWith('--')).map((p) => `${p}:${computed.getPropertyValue(p)}`).join(';');
    Array.from(element.children).forEach((child, i) => {
      if (!['SCRIPT', 'STYLE'].includes(child.tagName)) walk(child, `${path}>${child.tagName.toLowerCase()}[${i}]`);
    });
  };
  walk(document.body, 'body');
  return { styles, seen: Array.from(document.querySelectorAll('[data-sx]'), (e) => e.dataset.sx) };
};

async function run(out) {
  const { SNAP_URL = 'http://localhost:8111', SNAP_USER = 'admin', SNAP_PASSWORD = 'admin' } = process.env;
  const browser = await chromium.launch({ channel: 'chrome' });
  const states = {};
  const table = new Map(); // each distinct style is written once; states refer to it by number
  const number = (style) => table.get(style) ?? table.set(style, table.size).size - 1;
  const seen = new Set();
  try {
    for (const width of WIDTHS) {
      for (const staff of [false, true]) {
        const context = await browser.newContext({ viewport: { width, height: 900 }, reducedMotion: 'reduce' });
        // Nothing outside the site: map tiles and videos make runs slow and different from each other.
        await context.route((url) => url.origin !== new URL(SNAP_URL).origin, (route) => route.abort());
        const page = await context.newPage();
        page.setDefaultNavigationTimeout(180_000);
        page.on('dialog', (dialog) => dialog.dismiss());
        if (staff) {
          const signIn = await page.request.post(`${SNAP_URL}/api/login`, {
            headers: { Origin: SNAP_URL }, data: { username: SNAP_USER, password: SNAP_PASSWORD },
          });
          if (!signIn.ok()) throw new Error(`Sign-in failed (${signIn.status()})`);
        }
        // A busy machine can be slow to fill a screen; record it only once nothing says it is still loading.
        const settle = async () => {
          await page.waitForLoadState('networkidle');
          await page.waitForFunction(() => !/\bLoading\b/.test(document.body.innerText), null, { timeout: 60_000 }).catch(() => {});
          await page.waitForTimeout(300);
        };
        const open = async (path) => {
          for (let attempt = 1; ; attempt += 1) {
            try {
              await page.goto('about:blank');
              await page.goto(`${SNAP_URL}${path}`, { waitUntil: 'networkidle' });
              break;
            } catch (error) {
              if (attempt === 3) throw error;
              await page.waitForTimeout(5000);
            }
          }
          await page.addStyleTag({ content: '*, *::before, *::after { transition: none !important; animation: none !important; caret-color: transparent !important; }' });
          await settle();
        };
        const keep = async (name) => {
          await page.mouse.move(0, 0);
          await settle();
          const result = await page.evaluate(read);
          states[`${width} ${name}`] = Object.fromEntries(Object.entries(result.styles).map(([path, style]) => [path, number(style)]));
          result.seen.forEach((id) => seen.add(id));
        };
        for (const path of staff ? STAFF : PUBLIC) {
          await open(path);
          await keep(path);
          if (process.env.SNAP_BUTTONS === '0') continue;
          const names = (await page.locator(BUTTONS).allInnerTexts()).map((t) => t.trim()).filter((t) => t && !NEVER.test(t));
          for (const name of new Set(names)) {
            await open(path);
            const button = page.locator(BUTTONS).filter({ hasText: name }).first();
            if (!(await button.count())) continue;
            await button.click({ timeout: 15_000 }).then(() => keep(`${path} > ${name}`)).catch(() => {});
          }
        }
        await context.close();
      }
    }
  } finally {
    await browser.close();
  }
  await writeFile(out, JSON.stringify({ states, styles: [...table.keys()], seen: [...seen] }));
  console.log(`${Object.keys(states).length} states, ${seen.size} marked elements reached`);
}

const [first, ...rest] = process.argv.slice(2);
await (first === '--compare' ? compare(...rest) : run(first || 'styles.json'));

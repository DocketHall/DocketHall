// Takes the screenshots the help guides use, from a running DocketHall with sample data.
//
//   HELP_URL=http://localhost:8080 HELP_USER=admin HELP_PASSWORD=... node scripts/help-screenshots.mjs [screen ...]
//
// Never run it against a real city: whatever is on screen ends up in the repository.
// Needs Google Chrome. Images go to web/public/help/<screen>.png.
import { mkdir } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright-core';

const { HELP_URL = 'http://localhost:8080', HELP_USER, HELP_PASSWORD } = process.env;
const SCREENS = process.argv.slice(2).length ? process.argv.slice(2) : ['agendas', 'permits-apply'];

if (!HELP_USER || !HELP_PASSWORD) {
  console.error('Set HELP_USER and HELP_PASSWORD to an account on the sample site.');
  process.exit(1);
}

const out = fileURLToPath(new URL('../public/help/', import.meta.url));
await mkdir(out, { recursive: true });
const browser = await chromium.launch({ channel: 'chrome' });
try {
  const page = await browser.newPage({ viewport: { width: 1200, height: 800 }, reducedMotion: 'reduce' });
  const signIn = await page.request.post(`${HELP_URL}/api/login`, {
    headers: { Origin: HELP_URL },
    data: { username: HELP_USER, password: HELP_PASSWORD },
  });
  if (!signIn.ok()) throw new Error(`Sign-in failed (${signIn.status()})`);
  for (const screen of SCREENS) {
    await page.goto(`${HELP_URL}/app/${screen}`, { waitUntil: 'networkidle' });
    const file = `${out}${screen.replaceAll('/', '-')}.png`;
    await page.screenshot({ path: file });
    console.log(file);
  }
} finally {
  await browser.close();
}

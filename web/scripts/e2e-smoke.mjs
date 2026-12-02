import { chromium } from 'playwright-core';

const BASE = (process.env.E2E_URL || 'http://localhost:8080').replace(/\/$/, '');
const USER = process.env.E2E_USER || 'admin';
const PASS = process.env.E2E_PASS || 'admin';
const CHROME_PATH = process.env.CHROME_PATH || undefined;

async function main() {
  const browser = await chromium.launch({
    ...(CHROME_PATH ? { executablePath: CHROME_PATH } : {}),
    headless: true,
    args: ['--no-sandbox', '--disable-setuid-sandbox'],
  });
  const context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
  const page = await context.newPage();

  const errors = [];
  page.on('pageerror', (err) => errors.push(`pageerror: ${err.message}`));
  page.on('response', (res) => {
    if (res.status() >= 500) errors.push(`HTTP ${res.status()} on ${res.url()}`);
  });

  // 1. Public home page renders
  await page.goto(`${BASE}/`, { waitUntil: 'networkidle' });
  const homeTitle = await page.title();
  if (!homeTitle) throw new Error('Public home page has empty title');

  // 2. Staff login via /app
  await page.goto(`${BASE}/app`, { waitUntil: 'networkidle' });
  const userInput = page.locator('input[type="text"], input[name="username"], input[placeholder*="Username" i]').first();
  if (await userInput.isVisible().catch(() => false)) {
    await userInput.fill(USER);
    await page.locator('input[type="password"]').first().fill(PASS);
    await page.locator('button[type="submit"]').first().click();
    await page.waitForLoadState('networkidle');
  }

  // 3. Navigate key staff routes and verify clean rendering
  for (const hash of ['#agendas', '#permits-review', '#records', '#complaints-manage', '#calendar-manage', '#forms']) {
    await page.goto(`${BASE}/app${hash}`, { waitUntil: 'networkidle' });
    await page.waitForTimeout(250);
    const bodyText = await page.locator('body').innerText();
    if (!bodyText.trim()) throw new Error(`Empty body rendered on ${hash}`);
  }

  await browser.close();

  if (errors.length > 0) {
    console.error('Browser E2E errors detected:\n' + errors.join('\n'));
    process.exit(1);
  }
  console.log(`Playwright E2E smoke passed against ${BASE} with 0 console/page errors.`);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});

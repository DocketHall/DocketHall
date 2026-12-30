/**
 * Checks that need a whole task, or several pages. `run` returns the problems found.
 * Each entry in `faults` breaks the real page on purpose, and `run` must then find that problem.
 */
import { day } from '../fixtures/days.js';
import { agree } from '../fixtures/staffTasks.js';
import { STATES } from './states.js';

const json = (route, body, status = 200) => route.fulfill({ status, json: body });
const appears = (locator, timeout = 5000) => locator.waitFor({ state: 'visible', timeout }).then(() => true, () => false);

/** Press Tab until a control has the focus, as somebody without a mouse must. */
export async function tabTo(page, target, limit = 150) {
  for (let i = 0; i < limit; i++) {
    if (await target.evaluate((el) => el === document.activeElement).catch(() => false)) return true;
    await page.keyboard.press('Tab');
  }
  return false;
}

/** The session ends soon: say so in time, and let one press put it off. */
async function sessionTimeout(page, { minutes = 4 } = {}) {
  const problems = [];
  const add = (what) => problems.push({ criterion: '2.2.1', what });
  await page.route('**/api/me', async (route) => {
    const response = await route.fetch();
    const body = await response.json();
    await route.fulfill({ response, json: { ...body, session_expires_at: new Date(Date.now() + minutes * 60_000).toISOString() } });
  });
  await page.goto('/app/users', { waitUntil: 'networkidle' });
  const warning = page.getByRole('alert').filter({ hasText: /session will expire/i });
  if (!await appears(warning)) { add('nothing warns that the session is about to end'); return problems; }
  const left = Number((await warning.innerText()).match(/about (\d+) minute/)?.[1]);
  if (!(left >= 1)) add('the warning does not say how long is left');
  const more = warning.getByRole('button').first();
  if (!await tabTo(page, more)) add('the button for more time cannot be reached with the keyboard');
  await page.keyboard.press('Enter');
  if (!await warning.waitFor({ state: 'hidden', timeout: 5000 }).then(() => true, () => false)) add('the session cannot be made longer');
  return problems;
}

/** Signing in asks for nothing but what a browser can fill in or a person can paste. */
async function signIn(page) {
  const problems = [];
  const add = (what) => problems.push({ criterion: '3.3.8', what });
  const check = async (field, name, purposes) => {
    if (!purposes.includes(await field.getAttribute('autocomplete'))) add(`a password manager cannot tell what "${name}" is for`);
    const pasted = await field.evaluate((el) => {
      const data = new DataTransfer();
      data.setData('text/plain', 'secret');
      return el.dispatchEvent(new ClipboardEvent('paste', { clipboardData: data, bubbles: true, cancelable: true }));
    });
    if (!pasted) add(`nothing can be pasted into "${name}"`);
  };
  await page.goto('/', { waitUntil: 'networkidle' });
  await page.getByRole('button', { name: 'Sign In' }).first().click();
  const dialog = page.getByRole('dialog');
  await check(dialog.getByLabel(/Email or Username/), 'Email or Username', ['username', 'email']);
  await check(dialog.getByLabel(/^Password/), 'Password', ['current-password']);
  if (await dialog.locator('canvas, img:not([alt=""]), iframe[title*=captcha i], [class*=captcha i]').count()) add('there is a puzzle to solve');

  await page.route('**/api/login', (route) => route.fulfill({
    status: 401, headers: { 'X-TOTP-Required': 'true' }, json: { detail: 'TOTP verification code required' },
  }));
  await dialog.getByLabel(/Email or Username/).fill('someone');
  await dialog.getByLabel(/^Password/).fill('secret');
  await page.keyboard.press('Enter');
  const code = dialog.locator('input[autocomplete="one-time-code"], input[name*=totp i], input[id*=totp i]').first();
  if (await appears(code, 3000)) await check(code, 'the code from an app', ['one-time-code']);
  else add('the field for a code did not appear');
  return problems;
}

/** Words written for a recording are there for people who cannot hear it or see it. */
async function recordings(page) {
  const problems = [];
  const add = (criterion, what) => problems.push({ criterion, what });
  const api = (method, path, options) => agree(page, method, path, options);
  const preferences = await (await api('get', '/api/agendas/preferences')).json();
  const bodies = preferences.bodies?.length ? preferences.bodies : ['City Council'];
  const made = [];
  const meeting = async (title, media) => {
    const { id } = await (await api('post', '/api/agendas', { data: { title, body: bodies[0], meeting_date: day(20) } })).json();
    made.push(id);
    await api('patch', `/api/agendas/${id}`, { data: media });
    return id;
  };
  try {
    const video = await meeting('Recorded meeting', { media_url: 'https://media.example.com/meeting.mp4', media_type: 'video' });
    const audio = await meeting('Meeting heard only', { media_url: 'https://media.example.com/meeting.mp3', media_type: 'audio' });
    const published = preferences.categories.find((c) => c.warn_on_leave || /final/i.test(c.name)).name;
    const finalize = (id) => api('patch', `/api/agendas/${id}`, { data: { status: published } });
    if ((await finalize(video)).ok()) add('1.2.2', 'a video was published with no captions');
    if ((await finalize(audio)).ok()) add('1.2.1', 'a sound recording was published with no transcript');

    const words = 'Mayor: The meeting will come to order. The map on the screen shows the new path along Elm Street.';
    await api('post', `/api/agendas/${video}/captions`, { multipart: { file: { name: 'meeting.vtt', mimeType: 'text/vtt', buffer: Buffer.from(`WEBVTT\n\n00:00.000 --> 00:04.000\n${words}\n`) } } });
    for (const id of [video, audio]) await api('patch', `/api/agendas/${id}`, { data: { media_transcript: words, media_captions_confirmed: true } });
    for (const [id, what] of [[video, 'video'], [audio, 'sound recording']]) {
      const done = await finalize(id);
      if (!done.ok()) { add('1.2.1', `the ${what} could not be published with its words: ${await done.text()}`); return problems; }
    }

    await page.goto('/agendas', { waitUntil: 'networkidle' });
    await openRecording(page, 'Recorded meeting');
    const track = await page.locator('video').evaluate(async (el) => {
      const t = el.textTracks[0];
      if (!t) return null;
      for (let i = 0; i < 40 && !t.cues?.length; i++) await new Promise((r) => { setTimeout(r, 100); });
      return { showing: t.mode === 'showing', kind: t.kind, cues: t.cues?.length || 0 };
    }).catch(() => null);
    if (!track?.cues || track.kind !== 'captions') add('1.2.2', 'the video plays with no captions');
    else if (!track.showing) add('1.2.2', 'the captions are off when the video opens');
    if (!await transcript(page, 'The map on the screen')) add('1.2.3', 'the video has no text that tells what is said and shown');
    await page.goto('/agendas', { waitUntil: 'networkidle' });
    await openRecording(page, 'Meeting heard only');
    if (!await transcript(page, 'The map on the screen')) add('1.2.1', 'the sound recording has no transcript beside it');
    return problems;
  } finally {
    for (const id of made) {
      await api('patch', `/api/agendas/${id}`, { data: { status: '' } }).catch(() => {});
      await api('delete', `/api/agendas/${id}`).catch(() => {});
    }
  }
}
async function openRecording(page, title) {
  // Past meetings stay closed while there is an upcoming one. Searching opens them.
  await page.getByLabel('Search meetings').fill(title);
  const row = page.locator('main li, main tr, main .card, main article').filter({ hasText: title }).last();
  await row.getByRole('button', { name: /watch|listen|recording|play/i }).first().click();
}
async function transcript(page, words) {
  const more = page.getByRole('button', { name: /transcript/i }).or(page.locator('summary', { hasText: /transcript/i })).first();
  if (await more.isVisible()) await more.click();
  return appears(page.getByText(words).first(), 4000);
}

/** The other ways to find a page: the list of city services and the search on every public page, and the filter over the staff menu. */
async function otherWays(page, as) {
  const ways = [];
  const seen = (place) => page.evaluate((where) => [...document.querySelectorAll('a[href]')].filter((a) => a.checkVisibility({ visibilityProperty: true }))
    .map((a) => ({ to: new URL(a.href).pathname, name: a.innerText.trim(), place: where })), place);
  if (as === 'public') {
    await page.goto('/', { waitUntil: 'networkidle' });
    await page.getByRole('button', { name: 'City services and apps' }).click();
    await page.getByRole('dialog', { name: 'City services and apps' }).waitFor();
    ways.push(...(await seen('services')).filter((l) => l.to !== '/'));
    await page.keyboard.press('Escape');
    // The front page's cards are named after the page they open.
    await page.getByRole('button', { name: 'All Services' }).click();
    ways.push(...(await page.locator('main button').allInnerTexts()).map((name) => ({ opens: name.trim(), place: 'front page' })));
    await page.getByRole('group', { name: 'Popular resident actions' }).getByRole('button', { name: 'Pay a Bill' }).click();
    await page.waitForURL((url) => url.pathname !== '/');
    ways.push({ to: new URL(page.url()).pathname, name: 'Pay a Bill', place: 'front page' });
    return ways;
  }
  await page.goto('/app', { waitUntil: 'networkidle' });
  ways.push({ opens: (await page.locator('h1').first().innerText()).trim(), place: 'start page' });
  await page.getByRole('button', { name: /^Action items/i }).click();
  await page.getByRole('button', { name: /^View All/ }).click();
  await page.waitForURL((url) => url.pathname !== '/app');
  ways.push({ to: new URL(page.url()).pathname, name: 'View All', place: 'bell' });
  const full = page.getByRole('button', { name: 'Full', exact: true });
  if (await full.isVisible()) await full.click();
  const all = page.getByRole('button', { name: 'Expand all' });
  if (await all.isVisible()) await all.click();
  const listed = await page.evaluate(() => [...document.querySelectorAll('nav a[href]')].map((a) => ({ to: new URL(a.href).pathname, name: a.innerText.trim(), place: 'menu' })));
  ways.push(...listed);
  const filter = page.getByRole('searchbox', { name: 'Filter navigation menu' });
  const member = page.getByRole('tab', { name: 'Resident / Member' });
  if (await member.isVisible()) {
    await member.click();
    if (await all.isVisible()) await all.click();
    const own = await page.evaluate(() => [...document.querySelectorAll('nav a[href]')].map((a) => ({ to: new URL(a.href).pathname, name: a.innerText.trim(), place: 'menu', member: true })));
    listed.push(...own.filter((l) => !listed.some((k) => k.to === l.to)));
    ways.push(...own);
    await page.getByRole('tab', { name: 'Staff / Admin' }).click();
  }
  let atMember = false;
  for (const { to, name, member: theirs = false } of listed) {
    if (theirs !== atMember) { await member.click(); atMember = theirs; }
    await filter.fill(name);
    if (await page.locator(`nav a[href^="${to}"]`).filter({ hasText: name }).first().isVisible()) ways.push({ to, name, place: 'menu filter' });
  }
  return ways;
}

/** The menus, help and names are the same from page to page, and each page can be found in two ways. */
async function samePlaces(page, { as = 'public' } = {}) {
  const pages = [];
  const more = await otherWays(page, as);
  for (const state of STATES.filter((s) => s.as === as && !s.open && !s.extra)) {
    await page.goto(state.url, { waitUntil: 'networkidle' });
    pages.push(await page.evaluate((id) => {
      const visible = (el) => el.checkVisibility({ visibilityProperty: true });
      const links = [...document.querySelectorAll('a[href]')].filter(visible);
      const name = (el) => (el.getAttribute('aria-label') || el.innerText).trim().replace(/\s+/g, ' ');
      const inside = (selector) => [...document.querySelectorAll(selector)].filter(visible).map(name).filter(Boolean);
      const place = (el) => (el.closest('footer') ? 'footer' : el.closest('header') ? 'header' : el.closest('nav') ? 'menu' : 'page');
      return {
        id, title: document.title, heading: document.querySelector('main h1, h1')?.innerText.trim() || '',
        menu: inside('header a[href], header button, nav a[href], nav button'), foot: inside('footer a[href]'),
        help: links.filter((a) => /^(help|contact|get help)/i.test(name(a)) && place(a) !== 'page').map((a) => `${place(a)}: ${name(a)}`),
        links: links.map((a) => ({ to: new URL(a.href).pathname + new URL(a.href).search + new URL(a.href).hash, name: name(a), place: place(a) })).filter((l) => l.name),
      };
    }, state.id));
  }
  return comparePages(pages, more);
}

/** @param {any[]} pages What `samePlaces` saw on each page. @param {any[]} more Links found by searching or in lists. */
export function comparePages(pages, more = []) {
  const problems = [];
  const add = (criterion, what) => { if (!problems.some((p) => p.what === what)) problems.push({ criterion, what }); };
  const ordered = (criterion, part, what) => {
    const usual = pages[0][part];
    for (const p of pages) {
      const both = p[part].filter((n) => usual.includes(n));
      const expected = usual.filter((n) => both.includes(n));
      if ([...new Set(both)].join('|') !== [...new Set(expected)].join('|')) add(criterion, `${what} is in another order on ${p.id}`);
    }
  };
  ordered('3.2.3', 'menu', 'the menu');
  ordered('3.2.3', 'foot', 'the footer');

  const help = pages[0].help.join('|');
  for (const p of pages) if (p.help.join('|') !== help) add('3.2.6', `help is somewhere else on ${p.id}: ${p.help.join(', ') || 'nowhere'}, not ${help || 'nowhere'}`);
  if (!help) add('3.2.6', 'no page has a link to help');

  // One place, one name: the menus and footers call each page the same thing everywhere.
  const names = new Map();
  for (const p of pages) {
    for (const to of new Set(p.links.filter((l) => l.place !== 'page').map((l) => `${l.place} ${l.to}`))) {
      const called = [...new Set(p.links.filter((l) => `${l.place} ${l.to}` === to).map((l) => l.name))].sort().join(', ');
      if (names.has(to) && names.get(to) !== called) add('3.2.4', `${to} is called ${names.get(to)}, but ${called} on ${p.id}`);
      if (!names.has(to)) names.set(to, called);
    }
  }

  const titles = new Map();
  for (const p of pages) {
    if (titles.has(p.title)) add('2.4.2', `${titles.get(p.title)} and ${p.id} have the same title: ${p.title}`);
    titles.set(p.title, p.id);
  }

  const here = (p) => p.id.split('?')[0];
  for (const p of pages) {
    if (here(p) === '/' || here(p) === '/app') continue;
    // A menu that lists every page is one way; the footer, the front page and links from other pages are others.
    const ways = new Set(pages.flatMap((q) => (q === p ? [] : q.links.filter((l) => l.to.split(/[?#]/)[0] === here(p)).map((l) => (l.place === 'page' ? `page ${here(q)}` : l.place)))));
    for (const l of more) if (l.opens ? l.opens === p.heading : l.to === here(p) || l.to.startsWith(`${here(p)}/`)) ways.add(l.place);
    if (ways.size < 2) add('2.4.5', `only one way to find ${p.id}: ${[...ways].join(', ') || 'none'}`);
  }
  return problems;
}

/** Items on an agenda change places with a press of a button, not only by dragging. */
async function reordering(page) {
  const problems = [];
  const api = (method, path, options) => agree(page, method, path, options);
  const bodies = (await (await api('get', '/api/agendas/preferences')).json()).bodies || ['City Council'];
  const agenda = await (await api('post', '/api/agendas', { data: { title: 'Order of items', body: bodies[0], meeting_date: day(20) } })).json();
  try {
    for (const title of ['First thing', 'Second thing']) await api('post', `/api/agendas/${agenda.id}/items`, { data: { title, section: 'New Business' } });
    await page.goto(`/app/agendas/${agenda.id}`, { waitUntil: 'networkidle' });
    const itemsTab = page.getByRole('tab', { name: /items/i }).first();
    if (await itemsTab.isVisible()) await itemsTab.click();
    const down = page.getByRole('button', { name: 'Move item "First thing" down' });
    const order = async () => (await (await api('get', `/api/agendas/${agenda.id}`)).json()).items.map((i) => i.title).join();
    if (!await appears(down)) { problems.push({ criterion: '2.5.7', what: 'an agenda item can only be dragged' }); return problems; }
    const saved = page.waitForResponse((r) => r.request().method() !== 'GET', { timeout: 5000 }).catch(() => null);
    await down.click();
    await saved;
    if (await order() !== 'Second thing,First thing') problems.push({ criterion: '2.5.7', what: `the button did not move the item: ${await order()}` });
    return problems;
  } finally {
    await api('delete', `/api/agendas/${agenda.id}`);
  }
}

/** A resident asks for a record with the keyboard alone, from the top of the page to the answer. */
async function keyboardTask(page) {
  const problems = [];
  const add = (criterion, what) => problems.push({ criterion, what });
  await page.route('**/api/records/requests/public', (route) => (route.request().method() === 'POST'
    ? json(route, { request_number: 'PRR-1', due_date: '2027-01-03', status: 'Received' }, 201) : route.fallback()));
  await page.goto('/records', { waitUntil: 'networkidle' });
  const press = async (target, name) => {
    if (!await tabTo(page, target)) { add('2.1.1', `cannot reach ${name} with Tab`); return false; }
    await page.keyboard.press('Enter');
    return true;
  };
  if (!await press(page.getByRole('button', { name: '+ Request Public Record' }).first(), 'the button that opens the form')) return problems;
  if (!await tabTo(page, page.getByLabel('Records Subject'))) { add('2.1.1', 'cannot reach the subject'); return problems; }
  await page.keyboard.type('2025 paving contracts');
  if (!await press(page.getByRole('button', { name: 'Submit Request' }), 'the submit button')) return problems;
  const dialog = page.getByRole('dialog');
  if (!await appears(dialog)) { add('3.3.4', 'the request is sent without a chance to check it'); return problems; }
  if (!await press(dialog.getByRole('button', { name: 'Send Request' }), 'the button that sends it')) return problems;
  const read = page.locator('h3:focus', { hasText: 'PRR-1' }).waitFor({ timeout: 5000 });
  if (!await read.then(() => true, () => false)) {
    add('2.4.3', 'the focus does not go to the request number after the request is sent');
    // Without the focus there, only a live region could have told it.
    const said = await page.locator('[aria-live], [role=status], [role=alert]').filter({ hasText: 'PRR-1' }).count();
    if (!said) add('4.1.3', 'the request number is shown but not told to a screen reader');
  }
  return problems;
}

/** Someone signed in is not asked again for what they have already told the city. */
async function askedOnce(page, { blank = false } = {}) {
  const problems = [];
  const me = blank ? { role: 'applicant', permissions: [], effective_permissions: [], first_name: '', last_name: '', email: '', phone: '' } : { role: 'applicant', permissions: [], effective_permissions: [], first_name: 'Robin', last_name: 'Reyes', email: 'robin@example.com', phone: '555-0100' };
  await page.route('**/api/me', async (route) => {
    const response = await route.fetch();
    const body = await response.json();
    await route.fulfill({ response, json: { ...body, ...me } });
  });
  for (const [url, open] of [['/app/permits-apply'], ['/records', '+ Request Public Record'], ['/complaints', 'Request a City Service']]) {
    await page.goto(url, { waitUntil: 'networkidle' });
    if (open) await page.getByRole('button', { name: open }).first().click();
    await page.waitForTimeout(300);
    const asked = await page.evaluate(() => [...document.querySelectorAll('input[autocomplete$=email], input[autocomplete$=name], input[autocomplete$=tel]')]
      .filter((el) => el.checkVisibility() && !el.value).map((el) => el.labels?.[0]?.innerText || el.name));
    for (const label of asked) problems.push({ criterion: '3.3.7', what: `${url} asks again for "${label.trim()}"` });
  }
  return problems;
}

export const TASKS = [
  {
    id: 'session-timeout', as: 'staff', criteria: ['2.2.1'], run: sessionTimeout,
    faults: [
      { criterion: '2.2.1', name: 'no warning before signing out', run: (page) => sessionTimeout(page, { minutes: 60 }) },
      { criterion: '2.2.1', name: 'more time is refused', plant: (page) => page.route('**/api/session/extend', (route) => json(route, { detail: 'No' }, 500)) },
    ],
  },
  {
    id: 'sign-in', as: 'public', criteria: ['3.3.8'], run: signIn,
    faults: [
      { criterion: '3.3.8', name: 'pasting is blocked', plant: (page) => page.addInitScript(() => document.addEventListener('paste', (e) => e.preventDefault(), true)) },
    ],
  },
  {
    id: 'recordings', as: 'staff', criteria: ['1.2.1', '1.2.2', '1.2.3'], run: recordings,
    faults: [
      { criterion: '1.2.2', name: 'video without captions', plant: (page) => page.route('**/captions.vtt', (route) => route.fulfill({ status: 404 })) },
      { criterion: '1.2.1', name: 'sound recording without a transcript', plant: hideTranscript },
      { criterion: '1.2.3', name: 'video without a transcript', plant: hideTranscript },
    ],
  },
  { id: 'same-places-public', as: 'public', criteria: ['2.4.2', '2.4.5', '3.2.3', '3.2.4', '3.2.6'], run: (page) => samePlaces(page), faults: [] },  // see PAGE_FAULTS
  { id: 'same-places-staff', as: 'staff', criteria: ['2.4.2', '2.4.5', '3.2.3', '3.2.4', '3.2.6'], run: (page) => samePlaces(page, { as: 'staff' }), faults: [] },
  {
    id: 'reordering', as: 'staff', criteria: ['2.5.7'], run: reordering,
    faults: [{ criterion: '2.5.7', name: 'no buttons to move an item', plant: (page) => page.addInitScript(() => { document.addEventListener('DOMContentLoaded', () => { document.head.insertAdjacentHTML('beforeend', '<style>[aria-label^="Move item"] { display: none !important }</style>'); }); }) }],
  },
  {
    id: 'keyboard-task', as: 'public', criteria: ['2.1.1', '2.4.3', '3.3.4', '4.1.3'], run: keyboardTask,
    faults: [
      { criterion: '2.1.1', name: 'a button Tab does not reach', plant: skipSubmitButton },
      { criterion: '4.1.3', name: 'an answer nobody is told', plant: (page) => page.addInitScript(() => {
        const focus = HTMLElement.prototype.focus;
        HTMLElement.prototype.focus = function (options) { if (this.tagName !== 'H3') focus.call(this, options); };
        setInterval(() => document.querySelectorAll('[aria-live], [role=status], [role=alert]').forEach((el) => { el.removeAttribute('aria-live'); el.removeAttribute('role'); }), 20);
      }) },
    ],
  },
  { id: 'asked-once', as: 'staff', criteria: ['3.3.7'], run: askedOnce, faults: [{ criterion: '3.3.7', name: 'contact details not filled in', run: (page) => askedOnce(page, { blank: true }) }] },
];
function skipSubmitButton(page) {
  // At once when the page changes, not on a timer: Tab could reach the button before the timer ran.
  return page.addInitScript(() => new MutationObserver(() => {
    for (const b of document.querySelectorAll('button')) if (b.textContent.trim() === 'Submit Request' && b.tabIndex !== -1) b.tabIndex = -1;
  }).observe(document, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ['tabindex'] }));
}
function hideTranscript(page) {
  // As soon as the page changes, not on a timer: the check could read the words before the timer ran.
  return page.addInitScript(() => new MutationObserver(() => {
    for (const el of document.querySelectorAll('main *')) if (el.childElementCount === 0 && /The map on the screen/.test(el.textContent)) el.textContent = '';
  }).observe(document, { childList: true, subtree: true, characterData: true }));
}

/** Pages made up to be inconsistent, for `comparePages`. */
const link = (to, name, place) => ({ to, name, place });
const good = () => [1, 2, 3].map((n) => ({
  id: `/p${n}`, title: `Page ${n}`, heading: `Page ${n}`, menu: ['One', 'Two', 'Three'], foot: ['Help'], help: ['footer: Help'],
  links: [1, 2, 3].flatMap((m) => [link(`/p${m}`, `Page ${m}`, 'header'), link(`/p${m}`, `Page ${m}`, 'footer')]).concat(link('/help', 'Help', 'footer')),
}));
const broken = (change) => { const pages = good(); change(pages); return pages; };
export const PAGE_FAULTS = [
  { criterion: '2.4.2', name: 'two pages with one title', pages: broken((p) => { p[1].title = 'Page 1'; }) },
  { criterion: '2.4.5', name: 'a page only the menu leads to', pages: broken((p) => p.forEach((q) => { q.links = q.links.filter((l) => !(l.to === '/p3' && l.place === 'footer')); })) },
  { criterion: '3.2.3', name: 'a menu in another order', pages: broken((p) => { p[2].menu = ['Two', 'One', 'Three']; }) },
  { criterion: '3.2.4', name: 'one link with two names', pages: broken((p) => { p[2].links.find((l) => l.to === '/p1' && l.place === 'header').name = 'Start'; }) },
  { criterion: '3.2.6', name: 'help that moves', pages: broken((p) => { p[2].help = ['header: Help']; }) },
];
export const GOOD_PAGES = good();

/** Whole tasks with forms in several steps, done with the keyboard alone. Made as those in tasks.js are. */
import { day } from '../fixtures/days.js';
import { agree } from '../fixtures/staffTasks.js';
import { tabTo } from './tasks.js';

const appears = (locator, timeout = 8000) => locator.waitFor({ state: 'visible', timeout }).then(() => true, () => false);
const focused = (locator) => appears(locator.and(locator.page().locator(':focus')));
/** Words that a screen reader is told without moving: in a live region. */
const told = (page, words) => page.locator('[aria-live], [role=status], [role=alert]').filter({ hasText: words }).first()
  .waitFor({ state: 'attached', timeout: 8000 }).then(() => true, () => false);

function notes(page) {
  const problems = [];
  const add = (criterion, what) => { problems.push({ criterion, what }); return false; };
  const press = async (target, name, key = 'Enter') => {
    if (!await tabTo(page, target)) return add('2.1.1', `cannot reach ${name} with Tab`);
    await page.keyboard.press(key);
    return true;
  };
  return { problems, add, press };
}

/**
 * A resident chooses a place and a spot, holds it, agrees and promises to pay. `spot` is one that no other run uses,
 * because they run side by side.
 */
async function reserveSpot(page, { spot = '1-1' } = {}) {
  const { problems, add, press } = notes(page);
  await page.goto('/reserve/dock-season', { waitUntil: 'networkidle' });
  try {
    const place = page.getByLabel('Location');
    if (!await tabTo(page, place)) { add('2.1.1', 'cannot reach the location with Tab'); return problems; }
    await place.selectOption({ label: 'South dock' });
    await page.getByText('Paddle boards only.').waitFor();

    if (!await press(page.getByRole('button', { name: new RegExp(`^Spot ${spot} `) }), 'a spot')) return problems;
    if (!await told(page, `Selected: South dock ${spot}`)) add('4.1.3', 'choosing a spot does not say what is selected');

    const hold = page.getByRole('button', { name: /^Continue and hold/ });
    if (!await tabTo(page, page.getByLabel('Your name'))) { add('2.1.1', 'cannot reach the name with Tab'); return problems; }
    await page.keyboard.type('Pat Doe');
    const email = page.getByLabel('Email');
    if (!await tabTo(page, email)) { add('2.1.1', 'cannot reach the email with Tab'); return problems; }
    // The browser lets this address through, and the server does not.
    await page.keyboard.type('pat@example');
    if (!await press(hold, 'the button that holds the spot')) return problems;
    if (!await focused(email) || await email.getAttribute('aria-invalid') !== 'true') add('3.3.1', 'a wrong email is not pointed out at its field');
    if (!await tabTo(page, email)) { add('2.1.1', 'cannot reach the email with Tab'); return problems; }
    await page.keyboard.press('ControlOrMeta+a');
    await page.keyboard.type('pat@example.com');
    if (!await press(hold, 'the button that holds the spot')) return problems;

    const step = async (heading) => {
      if (!await appears(page.getByRole('heading', { name: heading }))) throw new Error(`The step ${heading} did not open`);
      if (!await focused(page.getByRole('heading', { name: heading }))) add('2.4.3', `the focus does not go to the step ${heading}`);
    };
    await step(/^Your details/);
    if (!await press(page.getByRole('checkbox', { name: /I accept this agreement/ }), 'the agreement', 'Space')) return problems;
    if (!await press(page.getByRole('button', { name: 'Continue', exact: true }), 'the button that goes on')) return problems;
    await step(/^Check your reservation/);
    const summary = await page.locator('.spot-summary').innerText();
    if (!summary.includes(`South dock, spot ${spot}`) || !summary.includes('$90.00')) add('3.3.4', 'the spot and the price are not shown before paying');
    if (!await press(page.getByRole('button', { name: /^I will pay \$90\.00/ }), 'the button that reserves')) return problems;
    await step(/^Reserved\. Pay \$90\.00 by/);
    return problems;
  } finally {
    const number = await page.evaluate(() => sessionStorage.getItem('dockethall_spot_order'));
    if (number) await agree(page, 'delete', `/api/calendar/spots/public/orders/${number}`);
  }
}

/**
 * A clerk finds out what an agenda lacks, goes to it, puts it right and publishes. The last answer is made up, so
 * that no other test meets this agenda on the public pages.
 */
async function publishAgenda(page, { asks = true } = {}) {
  const { problems, add, press } = notes(page);
  const api = (method, path, options) => agree(page, method, path, options);
  const { bodies, categories } = await (await api('get', '/api/agendas/preferences')).json();
  // The copy of a meeting that is over has no date yet.
  const over = await (await api('post', '/api/agendas', { data: { title: 'Checked by keyboard', body: bodies[0], meeting_date: day(-40) } })).json();
  await api('post', `/api/agendas/${over.id}/items`, { data: { title: 'Bridge repair', section: 'New Business' } });
  const { id } = await (await api('post', `/api/agendas/${over.id}/clone`)).json();
  try {
    await page.route(`**/api/agendas/${id}`, async (route) => {
      const request = route.request();
      if (request.method() !== 'PATCH' || !request.postDataJSON().status) return route.fallback();
      if (asks && !request.headers()['x-confirmed']) return route.fallback();
      const agenda = await (await api('get', `/api/agendas/${id}`)).json();
      const status = categories.find((c) => c.warn_on_leave || /final/i.test(c.name)).name;
      return route.fulfill({ json: { ...agenda, status, finalized_at: new Date().toISOString() } });
    });
    await page.goto(`/app/agendas/${id}/contents`, { waitUntil: 'networkidle' });
    if (!await press(page.getByRole('button', { name: /^Set the date/ }), 'the way to what is missing')) return problems;
    const date = page.getByLabel('Meeting Date');
    if (!await focused(date)) add('2.4.3', 'the focus does not go to the date that is missing');
    await date.fill(day(20));
    if (!await press(page.getByRole('button', { name: 'Save Details' }), 'the button that saves the date')) return problems;
    if (!await told(page, 'Meeting details saved')) add('4.1.3', 'nothing says that the date was saved');

    await page.getByText(/^Nothing is missing/).waitFor();
    if (!await press(page.getByRole('button', { name: 'Publish Agenda' }), 'the button that publishes')) return problems;
    const question = page.getByRole('dialog', { name: /^Publish the agenda/ });
    if (!await appears(question)) { add('3.3.4', 'the agenda is published without a chance to check'); return problems; }
    if (!await press(question.getByRole('button', { name: /^Publish/ }), 'the answer to the question')) return problems;
    if (!await told(page, 'Agenda published')) add('4.1.3', 'nothing says that the agenda was published');
    if (await page.evaluate(() => document.activeElement === document.body)) add('2.4.3', 'the focus is lost when the agenda is published');
    return problems;
  } finally {
    for (const made of [id, over.id]) await api('delete', `/api/agendas/${made}`);
  }
}

/** Break the page as soon as it changes, not on a timer: a check could come before the timer. */
const always = (change) => (page) => page.addInitScript(`new MutationObserver(${change}).observe(document, { childList: true, subtree: true, attributes: true })`);
const silent = always(`() => document.querySelectorAll('[aria-live], [role=status], [role=alert]').forEach((el) => { el.removeAttribute('aria-live'); el.removeAttribute('role'); })`);
/** Nothing moves the focus to an element that matches. */
const noFocusOn = (selector) => (page) => page.addInitScript((wanted) => {
  const focus = HTMLElement.prototype.focus;
  HTMLElement.prototype.focus = function (options) { if (!this.matches(wanted)) focus.call(this, options); };
}, selector);

export const FORM_TASKS = [
  {
    id: 'reserve-a-spot', as: 'public', criteria: ['2.1.1', '2.4.3', '3.3.1', '3.3.4', '4.1.3'], run: reserveSpot,
    faults: [
      {
        criterion: '2.1.1', name: 'spots that only a mouse can choose', run: (page) => reserveSpot(page, { spot: '1-2' }),
        plant: always(`() => document.querySelectorAll('button.spot').forEach((el) => { if (el.tabIndex !== -1) el.tabIndex = -1; })`),
      },
      { criterion: '4.1.3', name: 'a chosen spot that nobody is told of', run: (page) => reserveSpot(page, { spot: '1-3' }), plant: silent },
      {
        criterion: '3.3.1', name: 'a wrong email that no field shows', run: (page) => reserveSpot(page, { spot: '1-4' }),
        plant: (page) => page.addInitScript(() => {
          const set = Element.prototype.setAttribute;
          Element.prototype.setAttribute = function (name, value) { if (name !== 'aria-invalid') set.call(this, name, value); };
        }),
      },
      { criterion: '2.4.3', name: 'a new step that does not get the focus', run: (page) => reserveSpot(page, { spot: '2-1' }), plant: noFocusOn('h3') },
      {
        criterion: '3.3.4', name: 'a price that is not shown before paying', run: (page) => reserveSpot(page, { spot: '2-2' }),
        plant: always(`() => document.querySelectorAll('.spot-summary dd').forEach((el) => { if (el.textContent) el.textContent = ''; })`),
      },
    ],
  },
  {
    id: 'publish-an-agenda', as: 'staff', criteria: ['2.1.1', '2.4.3', '3.3.4', '4.1.3'], run: publishAgenda,
    faults: [
      { criterion: '3.3.4', name: 'an agenda published without a question', run: (page) => publishAgenda(page, { asks: false }) },
      { criterion: '4.1.3', name: 'an agenda published without a word', plant: silent },
      { criterion: '2.4.3', name: 'a link to what is missing that leads nowhere', plant: noFocusOn('#detail-date-input') },
    ],
  },
];

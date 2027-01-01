/** Checks that press, point and type. Nothing they do is sent to the server: see `holdBack`. */

const READS = new Set(['GET', 'HEAD', 'OPTIONS']);
const DESTROYS = /delete|remove|revoke|purge|void|refund|cancel|restore|release/i;
const destroys = (sent) => sent.startsWith('DELETE') || DESTROYS.test(sent);

const QUESTION = {
  key: 'test', seen: 'test', title: 'Go on?', because: ['This cannot be undone.'], button: 'Go On', danger: true, reason: '', min_reason: 0, max_reason: 0,
};

/**
 * Answer every request that would change something with a refusal, and keep a list of them. What would destroy something
 * is answered as the server does, with a question (`api/app/saving/ask_first.py`): a screen that does not show it asks nobody.
 */
export async function holdBack(page) {
  const held = [];
  await page.route((url) => url.pathname.startsWith('/api/'), (route) => {
    const request = route.request();
    if (READS.has(request.method())) return route.fallback();
    held.push(`${request.method()} ${new URL(request.url()).pathname}`);
    const asks = destroys(held.at(-1)) && !request.headers()['x-confirmed'];
    return route.fulfill(asks ? { status: 409, json: { detail: QUESTION.title, question: QUESTION } } : { status: 422, json: { detail: 'This test does not change anything' } });
  });
  // Printing and the browser's own questions would stop the test.
  await page.addInitScript(() => { window.print = () => {}; });
  await page.evaluate(() => { window.print = () => {}; });
  page.wcagAsked ??= [];
  if (!page.wcagListening) {
    page.wcagListening = true;
    page.on('dialog', (question) => {
      // "Leave this page?" comes from fields the checks changed, when they open the page afresh.
      if (question.type() === 'beforeunload') { question.accept().catch(() => {}); return; }
      page.wcagAsked.push(question.message());
      question.dismiss().catch(() => {});
    });
    // A dialog's code is fetched when it is first opened.
    page.wcagCode = { fetched: false };
    page.on('request', (request) => { if (/\.(js|css)$/.test(new URL(request.url()).pathname)) page.wcagCode.fetched = true; });
    page.on('popup', (other) => { other.close().catch(() => {}); });
  }
  return held;
}

/** React shows what it had to fetch no sooner than 300 ms after it began to wait, and slower on a busy computer. */
const AFTER_CODE = 1000;

/** Wait `ms`, and longer when that fetched any code: what it draws belongs to the last press. */
async function settle(page, ms = 120) {
  await page.waitForTimeout(ms);
  while (page.wcagCode?.fetched) {
    page.wcagCode.fetched = false;
    await page.waitForTimeout(AFTER_CODE);
  }
}
const spot = (page) => page.evaluate(() => [location.pathname, document.querySelectorAll('[role=dialog], [role=alertdialog]').length].join(' '));

/** Things that move, blink or change by themselves. */
export async function movement(page) {
  return page.evaluate(async () => {
    const { name, visible, intervals } = window.wcag;
    const problems = [];
    const pause = [...document.querySelectorAll('button')].some((b) => visible(b) && /pause|stop|hide/i.test(b.innerText || b.getAttribute('aria-label') || ''));
    const flashes = new Map();
    for (const move of document.getAnimations()) {
      const el = move.effect?.target;
      if (!el || !visible(el)) continue;
      const { iterations, duration } = move.effect.getComputedTiming();
      if (iterations * duration > 5000 && !pause) problems.push({ criterion: '2.2.2', what: `moves for more than 5 seconds with no way to stop it: ${name(el)}` });
      const steps = move.effect.getKeyframes?.() || [];
      const changes = steps.some((step) => ['opacity', 'color', 'backgroundColor', 'visibility'].some((property) => step[property] !== undefined && step[property] !== steps[0][property]));
      if (changes && duration < 334 && iterations * duration >= 1000) problems.push({ criterion: '2.3.1', what: `flashes ${Math.round(1000 / duration)} times a second: ${name(el)}` });
    }
    const watch = new MutationObserver((records) => {
      for (const { target } of records) {
        const el = target.nodeType === 1 ? target : target.parentElement;
        if (el) flashes.set(el, [...(flashes.get(el) || []), performance.now()]);
      }
    });
    watch.observe(document.body, { attributes: true, attributeFilter: ['style', 'class', 'hidden'], subtree: true });
    await new Promise((done) => { setTimeout(done, 1000); });
    watch.disconnect();
    // Two changes make one flash.
    for (const [el, times] of flashes) if (visible(el) && new Set(times.map(Math.round)).size > 6) problems.push({ criterion: '2.3.1', what: `blinks ${Math.floor(times.length / 2)} times a second: ${name(el)}` });

    // Bring forward everything the page does on a timer, and see whether what it shows changes.
    const shown = () => document.body.innerText;
    for (const run of [...intervals.values()]) {
      const before = shown();
      for (let i = 0; i < 3; i++) { run(); await new Promise((done) => { setTimeout(done, 60); }); }
      if (shown() !== before && !pause) problems.push({ criterion: '2.2.2', what: 'text changes by itself with no way to pause it' });
    }
    return problems;
  });
}

/** Extra content that comes up when something is pointed at or focused. */
export async function hoverContent(page) {
  const problems = [];
  const places = await page.evaluate(() => {
    const { name, visible } = window.wcag;
    const said = new Set();
    window.wcag.hovers = [...document.querySelectorAll('a[href], button, summary, [tabindex], [role=img], abbr, [class*=tip]')].filter((el) => {
      const look = `${el.tagName}|${el.className}`;
      if (!visible(el) || said.has(look)) return false;
      said.add(look);
      return true;
    });
    return window.wcag.hovers.map(name);
  });
  const extra = () => page.evaluate(() => {
    const { visible, name } = window.wcag;
    const found = [...document.querySelectorAll('body *')].filter((el) => /absolute|fixed/.test(getComputedStyle(el).position) && visible(el) && el.innerText?.trim() && !el.closest('.sr-only, .skip-link'));
    window.wcag.before ??= new Set(found);
    window.wcag.extra = found.find((el) => !window.wcag.before.has(el));
    if (!window.wcag.extra) return null;
    const r = window.wcag.extra.getBoundingClientRect();
    return { name: name(window.wcag.extra), x: r.x + r.width / 2, y: r.y + r.height / 2 };
  });
  const still = () => page.evaluate(() => window.wcag.extra.isConnected && window.wcag.visible(window.wcag.extra));
  await page.evaluate(() => { window.wcag.before = null; });
  await page.mouse.move(1, 1);
  await extra();
  for (const [i, place] of places.entries()) {
    const at = await page.evaluate((n) => {
      const el = window.wcag.hovers[n];
      el.scrollIntoView({ block: 'center' });
      const r = el.getBoundingClientRect();
      return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
    }, i);
    await page.evaluate(() => { window.wcag.before = null; });
    await extra();
    await page.mouse.move(at.x, at.y);
    const tip = await extra();
    if (!tip) continue;
    await page.mouse.move(tip.x, tip.y, { steps: 6 });
    if (!await still()) problems.push({ criterion: '1.4.13', what: `goes away when pointed at: ${tip.name}, from ${place}` });
    await page.mouse.move(at.x, at.y);
    if (await extra()) {
      await page.keyboard.press('Escape');
      if (await still()) problems.push({ criterion: '1.4.13', what: `Escape does not close it: ${tip.name}, from ${place}` });
    }
    await page.mouse.move(1, 1);
  }
  return problems;
}

/** Press on a control, slide off it and let go: nothing may happen. */
export async function pointerCancel(page, held) {
  const problems = [];
  const places = await page.evaluate(() => {
    const said = new Set();
    window.scrollTo(0, 0);
    // Controls that look alike are tried once, unless one of them listens for the press itself.
    const early = (el) => { const key = Object.keys(el).find((k) => k.startsWith('__reactProps$')); return ['onMouseDown', 'onPointerDown', 'onTouchStart'].filter((n) => (key && el[key][n]) || el[n.toLowerCase()]).join(); };
    return [...document.querySelectorAll('a[href], button, [role=tab], summary, input[type=checkbox], input[type=radio]')].filter((el) => {
      const look = `${el.tagName}|${el.className}|${early(el)}`;
      const r = el.getBoundingClientRect();
      if (!window.wcag.visible(el) || el.disabled || r.y < 0 || r.bottom > innerHeight || said.has(look)) return false;
      const top = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
      if (!top || !el.contains(top)) return false;
      said.add(look);
      return true;
    }).map((el) => { const r = el.getBoundingClientRect(); return { name: window.wcag.name(el), x: r.x + r.width / 2, y: r.y + r.height / 2 }; });
  });
  const state = () => page.evaluate(() => [location.href, document.querySelectorAll('[role=dialog]').length, document.querySelectorAll('[aria-expanded=true], :checked, [aria-selected=true], [aria-pressed=true]').length].join(' '));
  for (const place of places) {
    const before = `${await state()} ${held.length}`;
    await page.mouse.move(place.x, place.y);
    await page.mouse.down();
    await page.mouse.move(2, 2);
    await page.mouse.up();
    if (`${await state()} ${held.length}` !== before) {
      problems.push({ criterion: '2.5.2', what: `acts as soon as it is pressed: ${place.name}` });
      break;  // the page is no longer what it was
    }
  }
  return problems;
}

/** Everything that can be dragged, drawn or swiped has a plain button beside it that does the same. */
export async function dragging(page) {
  return page.evaluate(() => {
    const { name, visible, listened } = window.wcag;
    const problems = [];
    // Only what is `draggable`, a link and a picture can be dragged. React Aria listens for the start of a drag on every
    // button and link, to end the press, so for a link that alone says nothing unless there is a place to drop it.
    const handles = (el, ...names) => { const key = Object.keys(el).find((k) => k.startsWith('__reactProps$')); return key && names.some((n) => typeof el[key][n] === 'function'); };
    const takesDrops = listened.has('drop') || [...document.querySelectorAll('body *')].some((el) => handles(el, 'onDrop') || el.hasAttribute('ondrop'));
    for (const el of document.querySelectorAll('body *')) {
      const drags = el.draggable && !el.matches('a, img') || handles(el, 'onDrop') || el.hasAttribute('ondragstart')
        || (el.draggable && takesDrops && handles(el, 'onDragStart'));
      const swipes = handles(el, 'onPointerMove', 'onTouchMove', 'onMouseMove') || el.hasAttribute('onpointermove') || el.hasAttribute('ontouchmove');
      if (!(drags || swipes) || !visible(el)) continue;
      // A place to drop files, and a place to draw, have their plain control beside them.
      const near = el.matches('canvas') || !el.querySelector('button, input, a[href]') ? el.parentElement?.parentElement || el : el;
      const other = [...near.querySelectorAll('button, input[type=file], input[type=text], select, a[href]')].some((b) => visible(b.closest('label') || b)
        && (b.type === 'file' || /move|up|down|position|order|browse|choose|upload|select|assign|apply|close/i.test(`${b.getAttribute('aria-label') || ''} ${b.innerText || ''} ${b.title || ''}`)));
      if (!other && drags) problems.push({ criterion: '2.5.7', what: `can only be dragged: ${name(el)}` });
      if (!other && swipes) problems.push({ criterion: '2.5.1', what: `needs a drawn path: ${name(el)}` });
    }
    for (const gesture of ['gesturestart', 'gesturechange', 'touchmove']) if (listened.has(gesture)) problems.push({ criterion: '2.5.1', what: `the page follows fingers (${gesture})` });
    return problems;
  });
}

/** Change every field. That must not open, leave or submit anything, or move the focus. */
export async function changingFields(page) {
  const problems = [];
  // One of each kind: rows of a table have the same fields again and again.
  await page.evaluate(() => {
    const said = new Set();
    for (const el of document.querySelectorAll('input:not([type=hidden], [type=file], [type=submit], [type=button]), select, textarea')) {
      const kind = [el.tagName, el.type, el.className, el.options?.length, el.closest('tr, li, .card')?.className, el.closest('tr, li') ? '' : el.id || el.name || el.getAttribute('aria-label')].join('|');
      if (!said.has(kind) && window.wcag.visible(el)) el.dataset.wcagField = said.size;
      said.add(kind);
    }
  });
  const fields = page.locator('[data-wcag-field]');
  const count = Math.min(await fields.count(), 40);
  for (let i = 0; i < count; i++) {
    const field = fields.nth(i);
    if (!await field.isVisible() || !await field.isEnabled()) continue;
    const what = await field.evaluate((el) => window.wcag.name(el).replace('""', `"${el.labels?.[0]?.innerText || ''}"`));
    await field.evaluate((el) => { el.focus(); window.wcag.changing = el; });
    const before = await spot(page);
    await field.evaluate((el) => {
      const set = (property, value) => { Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), property).set.call(el, value); };
      if (el.matches('[type=checkbox], [type=radio]')) { el.click(); return; }
      if (el.tagName === 'SELECT') el.selectedIndex = (el.selectedIndex + 1) % el.options.length;
      else set('value', { date: '2027-01-15', time: '10:30', number: '3', email: 'a@example.com', color: '#123456', month: '2027-01', 'datetime-local': '2027-01-15T10:30' }[el.type] || 'a');
      el.dispatchEvent(new Event('input', { bubbles: true }));
      el.dispatchEvent(new Event('change', { bubbles: true }));
    });
    await settle(page, 60);
    const now = await spot(page);
    const moved = await page.evaluate(() => { const el = window.wcag.changing; return el.isConnected && document.activeElement !== el && document.activeElement !== document.body; });
    if (now !== before) { problems.push({ criterion: '3.2.2', what: `changing ${what} opened something or left the page` }); break; }
    if (moved) problems.push({ criterion: '3.2.2', what: `changing ${what} moved the focus` });
  }
  return problems;
}

/**
 * Press every kind of button on the page, one at a time. `look` runs on each dialog, tab and part that opens.
 * Finds things that are deleted without asking, focus that gets lost, states that are not told,
 * and messages that a screen reader would not hear.
 */
export async function pressEverything(page, held, { limit = 100, look } = {}) {
  const problems = [];
  const add = (criterion, what) => { if (!problems.some((p) => p.what === what)) problems.push({ criterion, what }); };
  const address = page.url();
  const list = () => page.evaluate(() => {
    const { visible, name } = window.wcag;
    const scope = document.querySelector('main') || document.body;
    const said = new Set();
    window.wcag.presses = [...scope.querySelectorAll('button:not([type=submit]), summary, [role=tab]')].filter((el) => {
      if (!visible(el) || el.disabled || el.getAttribute('aria-disabled') === 'true') return false;
      const look = `${el.className}|${(el.innerText || el.getAttribute('aria-label') || '').replace(/[\d“"].*/, '').trim().slice(0, 24)}`;
      if (said.has(look)) return false;
      said.add(look);
      return true;
    });
    return window.wcag.presses.map(name);
  });
  const names = (await list()).slice(0, limit);
  const mark = () => page.evaluate(() => {
    const said = [];
    window.wcag.said?.disconnect();
    window.wcag.saidWords = said;
    window.wcag.said = new MutationObserver((records) => {
      for (const record of records) {
        const at = record.target.nodeType === 1 ? record.target : record.target.parentElement;
        if (at?.closest('[aria-live], [role=status], [role=alert], [role=log]')) said.push(at.textContent);
        for (const node of record.addedNodes) if (node.nodeType === 1) for (const live of [node, ...node.querySelectorAll('[role=alert], [role=status]')]) if (live.matches('[role=alert], [role=status]')) said.push(live.textContent);
      }
    });
    window.wcag.said.observe(document.body, { childList: true, subtree: true, characterData: true });
    window.wcag.messages = new Set(document.querySelectorAll('.toast, [class*=error], [class*=success], [class*=alert]'));
  });

  for (let i = 0; i < names.length; i++) {
    if (page.url() !== address || await page.getByRole('dialog').count() || i === 0) {
      if (i) { await page.goto(address, { waitUntil: 'networkidle' }); page.wcagCode.fetched = false; await list(); }
    }
    const what = names[i];
    const before = await page.evaluate((n) => {
      const el = window.wcag.presses[n];
      if (!el?.isConnected || !window.wcag.visible(el)) return null;
      el.scrollIntoView({ block: 'center' });
      el.focus();
      return { expanded: el.getAttribute('aria-expanded'), selected: el.getAttribute('aria-selected'), pressed: el.getAttribute('aria-pressed') };
    }, i);
    if (!before) continue;
    await mark();
    const sent = held.length;
    const asked = page.wcagAsked.length;
    await page.keyboard.press('Enter');
    await settle(page, 200);
    const dialogs = await page.locator('[role=dialog], [role=alertdialog]').filter({ visible: true }).count();
    const requests = held.slice(sent);
    if (requests.some(destroys) && !dialogs && page.wcagAsked.length === asked) add('3.3.4', `does it at once, without asking: ${what} (${requests[0]})`);

    if (!dialogs && (before.selected === 'false' || before.expanded === 'false')) await look?.(what);

    if (dialogs && page.url() === address) {
      const inside = await page.evaluate(() => Boolean(document.activeElement?.closest('[role=dialog], [role=alertdialog]')));
      if (!inside) add('2.4.3', `the focus does not go to the dialog from ${what}`);
      const title = await page.evaluate(() => { const d = [...document.querySelectorAll('[role=dialog], [role=alertdialog]')].at(-1); return d.getAttribute('aria-label') || document.getElementById(d.getAttribute('aria-labelledby'))?.innerText || ''; });
      if (!title) add('4.1.2', `the dialog from ${what} has no name`);
      await look?.(title || what);
      await page.keyboard.press('Escape');
      await settle(page, 200);
      const back = await page.evaluate((n) => ({ open: document.querySelectorAll('[role=dialog], [role=alertdialog]').length, on: document.activeElement === window.wcag.presses[n], lost: document.activeElement === document.body, there: window.wcag.presses[n]?.isConnected }), i);
      if (!back.open && back.there && !back.on) add('2.4.3', `the focus does not come back to ${what}`);
    } else if (page.url() === address) {
      const after = await page.evaluate((n) => {
        const { visible, name, messages, saidWords } = window.wcag;
        const el = window.wcag.presses[n];
        const silent = [...document.querySelectorAll('.toast, [class*=error], [class*=success], [class*=alert]')]
          .filter((m) => visible(m) && !messages.has(m) && m.innerText?.trim() && !m.closest('.sr-only') && !m.matches('form, summary, button, a'))
          .filter((m) => !saidWords.some((words) => words.includes(m.innerText.trim().split('\n')[0].slice(0, 30))) && !m.contains(document.activeElement));
        return {
          there: Boolean(el?.isConnected && visible(el)), lost: document.activeElement === document.body,
          expanded: el?.getAttribute('aria-expanded'), selected: el?.getAttribute('aria-selected'), pressed: el?.getAttribute('aria-pressed'), silent: silent.map(name),
        };
      }, i);
      if (after.lost) add('2.4.3', `the focus is lost after ${what}`);
      if (after.there && before.selected === 'false' && after.selected !== 'true') add('4.1.2', `a chosen tab does not say it is chosen: ${what}`);
      for (const message of after.silent) add('4.1.3', `shown but not told to a screen reader: ${message}, after ${what}`);
    }
  }
  await page.evaluate(() => window.wcag?.said?.disconnect());
  return problems;
}

/** Send every form empty. The problem must be told in words, tied to its field, and be heard. */
export async function emptyForms(page, held) {
  const problems = [];
  const messages = [];
  const count = await page.locator('form').filter({ visible: true }).count();
  for (let i = 0; i < count; i++) {
    const form = page.locator('form').filter({ visible: true }).nth(i);
    const empty = await form.evaluate((el) => [...el.elements].filter((f) => f.required && !f.value && window.wcag.visible(f)).map((f) => (f.labels?.[0]?.innerText || f.getAttribute('aria-label') || f.name).replace(/[*:]|\(.*?\)|required/gi, '').trim()));
    const submit = form.locator('button[type=submit], button:not([type]), input[type=submit]').filter({ visible: true }).last();
    if (!empty.length || !await submit.count()) continue;
    const sent = held.length;
    await submit.click();
    await settle(page, 400);
    const told = await form.evaluate((el) => {
      const bad = [...el.elements].filter((f) => f.getAttribute('aria-invalid') === 'true' || (!el.noValidate && !f.checkValidity?.() && f === document.activeElement));
      const tied = bad.map((f) => [f.getAttribute('aria-describedby'), f.getAttribute('aria-errormessage')].join(' ').split(/\s+/).map((id) => (id && document.getElementById(id)?.innerText) || '').join(' ').trim() || (!el.noValidate && f.validationMessage) || '');
      const alerts = [...document.querySelectorAll('[role=alert]')].filter((a) => window.wcag.visible(a)).map((a) => a.innerText.trim()).filter(Boolean);
      return { bad: bad.length, tied, alerts, focus: bad.includes(document.activeElement) };
    });
    const where = `form with "${empty[0]}"`;
    if (held.length > sent) problems.push({ criterion: '3.3.1', what: `${where} was sent with required fields empty` });
    else if (!told.bad && !told.alerts.length) problems.push({ criterion: '3.3.1', what: `${where} was refused without a word` });
    else if (!told.focus && !told.alerts.length) problems.push({ criterion: '3.3.1', what: `${where}: the focus is not on the problem and nothing is announced` });
    else if (!told.alerts.length && told.tied.every((t) => !t)) problems.push({ criterion: '3.3.1', what: `${where}: the field does not say what is wrong` });
    const words = [...told.tied, ...told.alerts].filter(Boolean);
    messages.push({ field: empty[0], words: words[0] || '' });
    if (words.length && words.every((w) => /^(error|invalid|required|failed|bad request)[.!]?$/i.test(w))) problems.push({ criterion: '3.3.3', what: `${where} says only "${words[0]}"` });
  }
  return { problems, messages };
}

/**
 * WCAG checks measured in the browser. Each returns the problems it finds as `{ criterion, what }`,
 * so the same code runs on the site (spec 18) and on pages with planted faults (spec 19).
 */

import { changingFields, dragging, emptyForms, holdBack, hoverContent, movement, pointerCancel, pressEverything } from './actions.js';
import { inputPurpose, reading, textContrast } from './content.js';

export const TEXT_SPACING = '* { line-height: 1.5 !important; letter-spacing: 0.12em !important; word-spacing: 0.16em !important; } p { margin-bottom: 2em !important; }';
const DESKTOP = { width: 1280, height: 800 };
const PHONE = { width: 390, height: 844 };
const MAX_STOPS = 400;

/** Helpers the page needs. Added before the page loads, so it can also see what the page listens for. */
export async function prepare(context) {
  await context.addInitScript(() => {
    const listened = new Set();
    const add = EventTarget.prototype.addEventListener;
    EventTarget.prototype.addEventListener = function (type, ...rest) {
      // React listens for everything on its root, and on the body once a dialog or a menu is drawn there. It marks both first.
      const react = this instanceof Element && ((this.childElementCount === 0 && this.parentElement === document.body)
        || (this === document.body && Object.keys(this).some((k) => k.startsWith('_reactListening'))));
      if (!react) listened.add(type);
      return add.call(this, type, ...rest);
    };
    // Timers that repeat, so that a check need not wait for them.
    const intervals = new Map();
    const { setInterval: every, clearInterval: stop } = window;
    window.setInterval = (run, ...rest) => { const id = every(run, ...rest); intervals.set(id, run); return id; };
    window.clearInterval = (id) => { intervals.delete(id); stop(id); };
    const name = (el) => `${el.tagName.toLowerCase()} "${(el.getAttribute('aria-label') || el.innerText || el.getAttribute('name') || el.id || '').trim().replace(/\s+/g, ' ').slice(0, 50)}"`;
    const visible = (el) => el.checkVisibility({ visibilityProperty: true, opacityProperty: true }) && el.getClientRects().length > 0;
    // The browser itself turns any way of writing a color into numbers.
    const colors = new Map();
    let ctx;
    const color = (text) => {
      if (!colors.has(text)) {
        ctx ??= new OffscreenCanvas(1, 1).getContext('2d', { willReadFrequently: true });
        ctx.clearRect(0, 0, 1, 1);
        ctx.fillStyle = text;
        ctx.fillRect(0, 0, 1, 1);
        const [r, g, b, a] = ctx.getImageData(0, 0, 1, 1).data;
        colors.set(text, [r, g, b, a / 255]);
      }
      return colors.get(text);
    };
    const over = (top, below) => [0, 1, 2].map((i) => top[i] * top[3] + below[i] * (1 - top[3])).concat(1);
    const channel = (v) => { const c = v / 255; return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; };
    const luminance = (c) => 0.2126 * channel(c[0]) + 0.7152 * channel(c[1]) + 0.0722 * channel(c[2]);
    const contrast = (a, b) => { const x = luminance(a); const y = luminance(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
    // The language of a passage by its common short words, or its alphabet. Nothing when it is English or too short to tell.
    const COMMON = {
      en: 'the of and to in is for that you your with are this be on not or by from at an as it we our can will has have',
      es: 'el la los las de del y que en un una por para con su es se al lo como más está sus o',
      fr: 'le la les des du et que en un une pour par avec sur est dans au aux ce cette vous nous ou',
      de: 'der die das und ist nicht ein eine zu den dem mit für auf von im sie wir oder',
      vi: 'của và các là có được cho trong với không những một này để',
    };
    const words = (text) => {
      if (/[\u4e00-\u9fff]{4}/.test(text)) return 'zh';
      if (/[\u0600-\u06ff]{4}/.test(text)) return 'ar';
      if (/[\u0400-\u04ff]{4}/.test(text)) return 'ru';
      if (/[\uac00-\ud7af]{3}/.test(text)) return 'ko';
      const list = text.toLowerCase().match(/\p{L}+/gu) || [];
      if (list.length < 5) return '';
      const score = (language) => { const set = new Set(COMMON[language].split(' ')); return list.filter((w) => set.has(w)).length; };
      const [best] = Object.keys(COMMON).sort((a, b) => score(b) - score(a));
      return best !== 'en' && score(best) >= 3 && score(best) > 2 * score('en') ? best : '';
    };
    window.wcag = { listened, intervals, name, visible, color, over, luminance, contrast, words };
    // A dialog takes the focus back when it is lost. While `quiet`, it does not notice. Here, to be before the page's own.
    for (const type of ['focus', 'blur', 'focusin', 'focusout']) add.call(window, type, (e) => { if (window.wcag.quiet) e.stopImmediatePropagation(); }, true);
  });
}

/** What the page's structure shows without touching it. */
async function structure(page) {
  return page.evaluate(() => {
    const { listened, name, visible, color, contrast } = window.wcag;
    const problems = [];
    const add = (criterion, what) => problems.push({ criterion, what });
    const all = (selector) => [...document.querySelectorAll(selector)].filter(visible);

    for (const img of all('img')) if (!img.hasAttribute('alt')) add('1.1.1', `picture without alt text: ${img.getAttribute('src')}`);
    for (const el of all('svg[role=img], [role=img]')) {
      if (!el.getAttribute('aria-label') && !el.getAttribute('aria-labelledby') && !el.querySelector('title')) add('1.1.1', `drawing without a name: ${el.outerHTML.slice(0, 80)}`);
    }

    const headings = all('h1, h2, h3, h4, h5, h6');
    headings.forEach((h, i) => {
      if (i && Number(h.tagName[1]) - Number(headings[i - 1].tagName[1]) > 1) add('1.3.1', `heading level skipped: ${name(headings[i - 1])} then ${name(h)}`);
    });
    for (const radio of all('input[type=radio]')) {
      if (!radio.closest('fieldset, [role=radiogroup], [role=group]')) add('1.3.1', `radio buttons without a group: ${radio.name || name(radio)}`);
    }

    for (const media of document.querySelectorAll('audio, video')) {
      if (media.autoplay && !media.muted && !media.controls) add('1.4.2', `sound plays by itself: ${media.currentSrc || media.src}`);
    }

    const behind = (el) => {
      for (let at = el; at; at = at.parentElement) {
        const style = getComputedStyle(at);
        if (style.backgroundImage !== 'none') return null;
        const c = color(style.backgroundColor);
        if (c[3] > 0.99) return c;
      }
      return [255, 255, 255, 1];
    };
    for (const el of all('input:not([type=hidden], [type=file], [type=range], [type=color]), select, textarea')) {
      const style = getComputedStyle(el);
      if (el.disabled || (el.matches('[type=checkbox], [type=radio]') && style.appearance !== 'none')) continue;
      const outside = behind(el.parentElement);
      if (!outside) continue;
      const edge = color(style.borderBottomColor);
      const fill = color(style.backgroundColor);
      const best = Math.max(
        parseFloat(style.borderBottomWidth) > 0 && edge[3] > 0.9 ? contrast(edge, outside) : 1,
        fill[3] > 0.9 ? contrast(fill, outside) : 1,
      );
      if (best < 3) add('1.4.11', `faint edge (${best.toFixed(2)}:1) on ${name(el)}`);
    }

    // React keeps what an element handles beside it, so a click that no key can make is visible here.
    const usable = 'a[href], button, input, select, textarea, summary, label, option, [tabindex]:not([tabindex="-1"]), [contenteditable=true]';
    for (const el of document.querySelectorAll('body *')) {
      const key = Object.keys(el).find((k) => k.startsWith('__reactProps$'));
      const clicks = el.hasAttribute('onclick') || (key && typeof el[key].onClick === 'function');
      if (clicks && visible(el) && !el.matches(usable) && !el.querySelector(usable) && !el.closest(usable)) add('2.1.1', `works by mouse only: ${name(el)}`);
    }

    if (!document.title.trim()) add('2.4.2', 'the page has no title');
    if (listened.has('devicemotion') || listened.has('deviceorientation')) add('2.5.4', 'the page reacts to moving the device');

    if (!/^[a-z]{2,3}(-|$)/i.test(document.documentElement.lang)) add('3.1.1', 'the page does not say its language');
    return problems;
  });
}

/** Things to press that are small and too close together. */
async function targets(page) {
  const crowded = () => page.evaluate(() => {
    const { name, visible } = window.wcag;
    // On a scrolled page, what lies hidden under the fixed header would count as too close to the header's links.
    scrollTo({ top: 0, behavior: 'instant' });
    const problems = [];
    const all = (selector) => [...document.querySelectorAll(selector)].filter(visible);
    const box = (el) => ((el.matches('[type=checkbox], [type=radio]') && el.closest('label')) || el).getBoundingClientRect();
    // Cut down to a dot, for screen readers only, such as the button that closes a menu: nobody can press it.
    const cutAway = (el) => { for (let at = el; at; at = at.parentElement) if (at.clientWidth < 2 && at.clientHeight < 2 && getComputedStyle(at).overflow === 'hidden') return true; return false; };
    const targets = all('a[href], button, input:not([type=hidden]), select, summary, [role=tab]').filter((el) => !cutAway(el) || el.closest('label'));
    for (const el of targets) {
      const r = box(el);
      if (r.width < 2 || (r.width >= 24 && r.height >= 24)) continue;
      const inSentence = el.tagName === 'A' && getComputedStyle(el).display === 'inline' && el.parentElement.innerText.trim().length > el.innerText.trim().length + 3;
      if (inSentence) continue;
      const x = r.x + r.width / 2;
      const y = r.y + r.height / 2;
      const crowded = targets.some((other) => {
        if (other === el || other.contains(el) || el.contains(other)) return false;
        const o = box(other);
        const small = o.width < 24 || o.height < 24;
        const gap = small
          ? Math.hypot(o.x + o.width / 2 - x, o.y + o.height / 2 - y) - 12
          : Math.hypot(Math.max(o.x - x, 0, x - o.right), Math.max(o.y - y, 0, y - o.bottom));
        return gap < 12;
      });
      if (crowded) problems.push({ criterion: '2.5.8', what: `${Math.round(r.width)}×${Math.round(r.height)} target too close to another: ${name(el)}` });
    }
    return problems;
  });
  const found = await crowded();
  await page.setViewportSize(PHONE);
  await page.waitForTimeout(80);
  found.push(...(await crowded()).map(({ criterion, what }) => ({ criterion, what: `on a phone: ${what}` })));
  await page.setViewportSize(DESKTOP);
  await page.waitForTimeout(80);
  return found;
}

/** Names of the controls, as the browser hands them to a screen reader. */
async function names(page) {
  const client = await page.context().newCDPSession(page);
  const { nodes } = await client.send('Accessibility.getFullAXTree');
  await client.detach();
  const controls = new Set(['button', 'link', 'textbox', 'searchbox', 'combobox', 'listbox', 'checkbox', 'radio', 'switch', 'slider', 'spinbutton', 'tab', 'menuitem', 'dialog']);
  return nodes
    .filter((n) => !n.ignored && controls.has(n.role?.value) && !String(n.name?.value || '').trim())
    .map((n) => ({ criterion: '4.1.2', what: `${n.role.value} without a name` }));
}

/** Make the next Tab start from the top of the page, as it does for someone who has just arrived. */
const toTop = (page) => page.evaluate(() => {
  const had = document.body.getAttribute('tabindex');
  document.body.tabIndex = -1;
  document.body.focus();
  if (had === null) document.body.removeAttribute('tabindex'); else document.body.setAttribute('tabindex', had);
  document.activeElement?.blur();
  window.scrollTo(0, 0);
});

/** The skip link moves the focus past the header. */
async function skipLink(page) {
  if (await page.getByRole('dialog').count()) return [];
  await toTop(page);
  await page.keyboard.press('Tab');
  await page.keyboard.press('Enter');
  const inMain = await page.evaluate(() => Boolean(document.activeElement?.closest('main, [role=main]')));
  return inMain ? [] : [{ criterion: '2.4.1', what: 'the first Tab stop does not skip to the main content' }];
}

const settled = (page) => page.evaluate(() => Promise.all(document.getAnimations()
  .filter((a) => a.effect?.getComputedTiming().iterations !== Infinity).map((a) => a.finished.catch(() => {}))));

/** Pixels that differ between two pictures, and how many of them differ by 3:1. */
function compare(page, focused, plain) {
  return page.evaluate(async (pictures) => {
    const [a, b] = await Promise.all(pictures.map(async (data) => {
      const image = new Image();
      image.src = `data:image/png;base64,${data}`;
      await image.decode();
      const canvas = new OffscreenCanvas(image.width, image.height);
      const ctx = canvas.getContext('2d');
      ctx.drawImage(image, 0, 0);
      return ctx.getImageData(0, 0, image.width, image.height).data;
    }));
    let changed = 0;
    let strong = 0;
    for (let i = 0; i < a.length; i += 4) {
      if (Math.abs(a[i] - b[i]) + Math.abs(a[i + 1] - b[i + 1]) + Math.abs(a[i + 2] - b[i + 2]) <= 12) continue;
      changed++;
      if (window.wcag.contrast(a.subarray(i, i + 3), b.subarray(i, i + 3)) >= 3) strong++;
    }
    return { changed, strong };
  }, [focused.toString('base64'), plain.toString('base64')]);
}

/** Press Tab through the whole page. Controls that look alike have their focus ring measured once. */
async function keyboardWalk(page) {
  const problems = [];
  const measured = new Set();
  const address = page.url();
  const dialogs = await page.getByRole('dialog').count();
  await page.evaluate(() => {
    const { visible, name } = window.wcag;
    const stops = [];
    window.wcag.stops = stops;
    /** What Tab should have reached by now, and has not. */
    window.wcag.missed = () => [...(document.querySelector('[role=dialog]') || document).querySelectorAll('a[href], button, input, select, textarea, summary, [tabindex]')]
      .filter((other) => other.tabIndex >= 0 && !other.disabled && visible(other) && !stops.includes(other) && !other.closest('[inert]')
        && !(other.type === 'radio' && stops.some((stop) => stop.type === 'radio' && stop.name === other.name)));
    // For a panel that closes when Tab leaves it, where the walk does not come back to where it began.
    window.wcag.left = () => window.wcag.missed().map(name);
    // Start at the edge of the dialog, so that Tab comes to its first control.
    const dialog = document.querySelector('[role=dialog]');
    if (dialog && !dialog.hasAttribute('tabindex')) dialog.tabIndex = -1;
    dialog?.focus({ preventScroll: true });
  });
  let left = dialogs ? await page.evaluate(() => window.wcag.left()) : [];
  if (!dialogs) await toTop(page);
  let ended = false;

  for (let i = 0; i < MAX_STOPS && !ended; i++) {
    await page.keyboard.press('Tab');
    await settled(page);
    const open = await page.getByRole('dialog').count();
    if (page.url() === address && open < dialogs) {
      // A panel beside the page closes when Tab goes past its end. The page itself is walked when nothing is open.
      if (left.length) problems.push({ criterion: '2.1.2', what: `Tab never reaches ${left.slice(0, 5).join(', ')}` });
      return problems;
    }
    if (page.url() !== address || open !== dialogs) {
      problems.push({ criterion: '3.2.1', what: `reaching stop ${i + 1} opened something: ${page.url()}` });
      break;
    }
    const stop = await page.evaluate(() => {
      const el = document.activeElement;
      const { stops, name } = window.wcag;
      // A date field, a player or a frame takes several presses: its parts are not visible from here.
      const inside = el?.matches('input[type^=date], input[type=time], input[type=month], input[type=week], audio, video, iframe') && stops.at(-1) === el;
      window.wcag.presses = inside ? window.wcag.presses + 1 : 0;
      if (inside && window.wcag.presses < 12) return { inside };
      if (!el || el === document.body || stops.includes(el)) {
        // Back where it was: a trap if part of the page was never reached. A dialog holds focus on purpose.
        const back = stops.indexOf(el);
        return { ended: true, trapped: !document.querySelector('[role=dialog]') && back > 0, missed: window.wcag.missed().map(name) };
      }
      stops.push(el);
      const label = el.closest('label');
      // A file picker hidden inside its label is drawn as the label, so the label must show the focus.
      const own = el.getBoundingClientRect();
      const shown = label && (own.width < 2 || own.height < 2) ? label : el;
      const r = shown.getBoundingClientRect();
      const s = getComputedStyle(shown);
      const points = [[0.5, 0.5], [0.1, 0.2], [0.9, 0.2], [0.1, 0.8], [0.9, 0.8]].map(([x, y]) => [r.x + r.width * x, r.y + r.height * y])
        .filter(([x, y]) => x >= 0 && y >= 0 && x < innerWidth && y < innerHeight);
      const seen = points.some(([x, y]) => { const top = document.elementFromPoint(x, y); return top && (el.contains(top) || top.contains(el) || label?.contains(top)); });
      return {
        name: name(el), size: r.width >= 2 && r.height >= 2, seen,
        look: [shown.tagName, el.type, shown.className, s.backgroundColor, s.color, s.borderColor].join('|'),
        clip: { x: Math.max(0, r.x - 6), y: Math.max(0, r.y - 6), width: Math.min(innerWidth - Math.max(0, r.x - 6), r.width + 12), height: Math.min(innerHeight - Math.max(0, r.y - 6), r.height + 12) },
        edge: 2 * (Math.min(r.width, innerWidth) + Math.min(r.height, innerHeight)),
      };
    });
    if (stop.inside) continue;
    if (dialogs) left = await page.evaluate(() => window.wcag.left());
    if (stop.ended) {
      if (stop.trapped) problems.push({ criterion: '2.1.2', what: `Tab goes round part of the page and never leaves, after ${i} presses` });
      else if (stop.missed.length) problems.push({ criterion: '2.1.2', what: `Tab never reaches ${stop.missed.slice(0, 5).join(', ')}` });
      ended = true;
    } else if (!stop.size) {
      problems.push({ criterion: '2.4.7', what: `focus goes to something invisible: ${stop.name}` });
    } else if (!stop.seen) {
      problems.push({ criterion: '2.4.11', what: `covered while focused: ${stop.name}` });
    } else if (!measured.has(stop.look) && stop.clip.width > 1 && stop.clip.height > 1) {
      measured.add(stop.look);
      const shot = () => page.screenshot({ clip: stop.clip, animations: 'disabled', caret: 'hide' });
      const focused = await shot();
      await page.evaluate(() => { window.wcag.quiet = true; window.wcag.held = document.activeElement; window.wcag.held.blur(); });
      await settled(page);
      const plain = await shot();
      await page.evaluate(() => { window.wcag.held.focus({ preventScroll: true, focusVisible: true }); window.wcag.quiet = false; });
      const { changed, strong } = await compare(page, focused, plain);
      if (changed < stop.edge / 2) problems.push({ criterion: '2.4.7', what: `no visible focus on ${stop.name}` });
      else if (strong < stop.edge / 2) problems.push({ criterion: '1.4.11', what: `faint focus ring on ${stop.name}` });
    }
  }
  if (!ended && !problems.some((p) => p.criterion === '3.2.1')) problems.push({ criterion: '2.1.2', what: `Tab had not reached the end after ${MAX_STOPS} stops` });
  return problems;
}

/** Text cut off inside its own box, or lying over other text. */
const cutText = (page) => page.evaluate(() => [...document.querySelectorAll('button, a, th, td, span, label, legend, h1, h2, h3, h4, p, li, [role=tab]')]
  .filter((el) => {
    if (!el.innerText?.trim() || el.closest('.sr-only, .skip-link') || !window.wcag.visible(el) || el.clientWidth < 5) return false;
    const s = getComputedStyle(el);
    const wide = /hidden|clip/.test(s.overflowX) && el.scrollWidth > el.clientWidth + 2;
    const tall = /hidden|clip/.test(s.overflowY) && el.scrollHeight > el.clientHeight + 2;
    return wide || tall;
  }).map(window.wcag.name));

const sideways = (page) => page.evaluate(() => document.documentElement.scrollWidth - innerWidth);

const controls = (page) => page.evaluate(() => [...document.querySelectorAll('main a[href], main button, main input, main select, main textarea')]
  .filter((el) => window.wcag.visible(el) && !el.disabled).length);

/** Zoom, small screens, turned screens and wider text. */
async function sizes(page) {
  const problems = [];
  const fits = async (criterion, size, when) => {
    await page.setViewportSize(size);
    await page.waitForTimeout(80);
    const over = await sideways(page);
    if (over > 2) problems.push({ criterion, what: `${when}: the page is ${over}px too wide` });
  };
  const before = new Set(await cutText(page));
  const newlyCut = async (criterion, when) => {
    for (const text of await cutText(page)) if (!before.has(text)) problems.push({ criterion, what: `${when}: text is cut off in ${text}` });
  };

  const style = await page.addStyleTag({ content: TEXT_SPACING });
  await page.waitForTimeout(80);
  await newlyCut('1.4.12', 'with wider text spacing');
  if (await sideways(page) > 2) problems.push({ criterion: '1.4.12', what: 'with wider text spacing the page scrolls sideways' });
  await style.evaluate((el) => el.remove());

  await fits('1.4.4', { width: 640, height: 400 }, 'at 200% zoom');
  await newlyCut('1.4.4', 'at 200% zoom');
  await fits('1.4.10', { width: 320, height: 640 }, 'at 320px');
  await page.setViewportSize(PHONE);
  await page.waitForTimeout(80);
  const upright = await controls(page);
  await page.setViewportSize({ width: 844, height: 390 });
  await page.waitForTimeout(80);
  if (upright > 0 && await controls(page) === 0) problems.push({ criterion: '1.3.4', what: 'the controls are gone when the phone is on its side' });
  await page.setViewportSize(DESKTOP);
  await page.waitForTimeout(80);
  return problems;
}

/** Single keys do nothing outside a text field. */
async function singleKeys(page) {
  const problems = [];
  const state = () => page.evaluate(() => [location.href, document.querySelectorAll('[role=dialog]').length, document.activeElement === document.body, document.querySelectorAll('body *').length > 0 ? document.title : ''].join('|'));
  await page.evaluate(() => { document.activeElement?.blur(); });
  if (await page.getByRole('dialog').count()) return problems;
  const before = await state();
  for (const key of 'abcdefghijklmnopqrstuvwxyz0123456789/?.,;[]') {
    await page.keyboard.press(key);
    if (await state() !== before) {
      problems.push({ criterion: '2.1.4', what: `pressing "${key}" does something` });
      break;
    }
  }
  return problems;
}

/** Each check, with the criteria it can find problems with. */
export const CHECKS = [
  { id: 'structure', criteria: ['1.1.1', '1.3.1', '1.4.2', '1.4.11', '2.1.1', '2.4.2', '2.5.4', '3.1.1'], run: structure },
  { id: 'targets', criteria: ['2.5.8'], run: targets },
  { id: 'names', criteria: ['4.1.2'], run: names },
  { id: 'text-contrast', criteria: ['1.4.3'], run: textContrast },
  { id: 'reading', criteria: ['1.3.2', '1.4.1', '2.4.3', '2.5.3', '3.1.2', '3.3.2'], run: reading },
  { id: 'input-purpose', criteria: ['1.3.5'], run: inputPurpose },
  { id: 'single-keys', criteria: ['2.1.4'], run: singleKeys },
  { id: 'keyboard-walk', criteria: ['1.4.11', '2.1.2', '2.4.7', '2.4.11', '3.2.1'], run: keyboardWalk },
  { id: 'sizes', criteria: ['1.3.4', '1.4.4', '1.4.10', '1.4.12'], run: sizes },
  { id: 'skip-link', criteria: ['2.4.1'], run: skipLink },  // last: it follows a link
];

/** Checks that use the page. None of what they do reaches the server. */
export const USE_CHECKS = [
  { id: 'movement', criteria: ['2.2.2', '2.3.1'], run: movement },
  { id: 'hover-content', criteria: ['1.4.13'], run: hoverContent },
  { id: 'pointer-cancel', criteria: ['2.5.2'], run: pointerCancel },
  { id: 'dragging', criteria: ['2.5.1', '2.5.7'], run: dragging },
  { id: 'empty-forms', criteria: ['3.3.1', '3.3.3'], run: async (page, held) => (await emptyForms(page, held)).problems },
  { id: 'changing-fields', criteria: ['3.2.2'], run: changingFields },
  {
    id: 'press-everything', criteria: ['2.4.3', '3.3.4', '4.1.2', '4.1.3', '1.3.2', '1.3.5', '1.4.1', '1.4.3', '2.5.3', '3.1.2', '3.3.2'],
    run: (page, held) => {
      const inside = [];
      return pressEverything(page, held, {
        look: async (title) => {
          for (const read of [names, textContrast, reading, inputPurpose]) {
            for (const problem of await read(page)) inside.push({ ...problem, what: `in "${title}": ${problem.what}` });
          }
        },
      }).then((problems) => [...problems, ...inside]);
    },
  },
];

async function run(page, checks, ...more) {
  const problems = [];
  for (const check of checks) {
    for (const problem of await check.run(page, ...more)) {
      if (!check.criteria.includes(problem.criterion)) throw new Error(`${check.id} does not list ${problem.criterion}`);
      problems.push({ check: check.id, ...problem });
    }
  }
  return problems;
}

export async function runChecks(page) {
  await page.setViewportSize(DESKTOP);
  return run(page, CHECKS);
}

export async function useChecks(page) {
  await page.setViewportSize(DESKTOP);
  return run(page, USE_CHECKS, await holdBack(page));
}

/** Checks of what a page says and how it looks, measured without pressing anything. */

/** Read the pixels of a picture inside the page. */
const pixels = `async (data) => {
  const image = new Image();
  image.src = 'data:image/png;base64,' + data;
  await image.decode();
  const canvas = new OffscreenCanvas(image.width, image.height);
  const ctx = canvas.getContext('2d');
  ctx.drawImage(image, 0, 0);
  return ctx.getImageData(0, 0, image.width, image.height).data;
}`;

/** Text that is hard to read against what is behind it. Over a picture or a gradient, the real pixels are measured. */
export async function textContrast(page) {
  const { problems, overPictures } = await page.evaluate(() => {
    const { color, over, contrast, name, visible } = window.wcag;
    const problems = [];
    const overPictures = [];
    const seen = new Set();
    const inactive = (el) => el.closest(':disabled, [aria-disabled=true]');
    const dialog = [...document.querySelectorAll('[aria-modal=true], dialog:modal')].filter(visible).at(-1);  // what is behind it is dimmed, and cannot be used
    const measure = (el, style, text) => {
      const size = parseFloat(style.fontSize);
      const needed = size >= 24 || (size >= 18.66 && Number(style.fontWeight) >= 700) ? 3 : 4.5;
      const layers = [];
      let faded = 1;
      let picture = false;
      for (let at = el; at; at = at.parentElement) {
        const s = getComputedStyle(at);
        faded *= Number(s.opacity);
        if (layers.at(-1)?.[3] === 1) continue;
        if (s.backgroundImage !== 'none') picture = true;
        layers.push(color(s.backgroundColor));
      }
      const r = el.getBoundingClientRect();
      if (r.width && [...document.elementsFromPoint(r.x + r.width / 2, r.y + r.height / 2)].some((e) => e.matches('img, video, canvas') && !el.contains(e))) picture = true;
      const ink = color(style.color);
      if (picture) {
        el.dataset.wcagText = overPictures.length;
        overPictures.push({ ink, needed, name: name(el) });
        return;
      }
      const under = layers.reverse().reduce((below, layer) => over(layer, below), [255, 255, 255, 1]);
      const ratio = contrast(over([ink[0], ink[1], ink[2], ink[3] * faded], under), under);
      const key = [style.color, under.join(), needed, el.tagName].join('|');
      if (ratio < needed - 0.005 && !seen.has(key)) {
        seen.add(key);
        problems.push({ criterion: '1.4.3', what: `contrast ${ratio.toFixed(2)}:1, needs ${needed}:1, on ${text}` });
      }
    };
    for (const el of document.querySelectorAll('body, body *')) {
      if (!visible(el) || inactive(el) || el.closest('.sr-only, svg, noscript') || (dialog && !dialog.contains(el))) continue;
      const own = [...el.childNodes].some((n) => n.nodeType === 3 && /[\p{L}\p{N}]/u.test(n.textContent));
      if (own && el.tagName !== 'OPTION') measure(el, getComputedStyle(el), name(el));
      if (el.matches('input, textarea') && el.placeholder && !el.value) measure(el, { ...getComputedStyle(el), color: getComputedStyle(el, '::placeholder').color, fontSize: getComputedStyle(el).fontSize, fontWeight: '400' }, `placeholder "${el.placeholder}"`);
      if (el.matches('input:not([type=checkbox], [type=radio], [type=range], [type=color], [type=file]), select, textarea') && el.value) measure(el, getComputedStyle(el), name(el));
    }
    return { problems, overPictures };
  });

  for (const [i, text] of overPictures.entries()) {
    const at = page.locator(`[data-wcag-text="${i}"]`);
    if (!await at.isVisible()) continue;
    await at.scrollIntoViewIfNeeded();
    const hide = await page.addStyleTag({ content: `[data-wcag-text="${i}"], [data-wcag-text="${i}"] * { color: transparent !important; text-shadow: none !important; }` });
    const shot = await at.screenshot({ animations: 'disabled' });
    await hide.evaluate((el) => el.remove());
    const worst = await page.evaluate(async ([data, ink, read]) => {
      const px = await (0, eval)(`(${read})`)(data);
      const ratios = [];
      for (let i = 0; i < px.length; i += 16) ratios.push(window.wcag.contrast(window.wcag.over(ink, [px[i], px[i + 1], px[i + 2], 1]), [px[i], px[i + 1], px[i + 2]]));
      ratios.sort((a, b) => a - b);
      return ratios[Math.floor(ratios.length * 0.02)];  // a few pixels belong to edges and corners
    }, [shot.toString('base64'), text.ink, pixels]);
    if (worst < text.needed) problems.push({ criterion: '1.4.3', what: `contrast ${worst.toFixed(2)}:1 over a picture or gradient, needs ${text.needed}:1, on ${text.name}` });
  }
  return problems;
}

/** Reading order against where things are drawn, links told apart by color alone, names, languages and labels. */
export async function reading(page) {
  return page.evaluate(() => {
    const { color, contrast, name, visible, words } = window.wcag;
    const problems = [];
    const add = (criterion, what) => { if (!problems.some((p) => p.what === what)) problems.push({ criterion, what }); };
    const all = (selector) => [...document.querySelectorAll(selector)].filter(visible);

    // Read in the order of the page's code. What comes later must not be drawn before.
    for (const parent of document.querySelectorAll('body, body *')) {
      if (parent.closest('svg') || parent.children.length < 2) continue;
      const parts = [...parent.children].filter((el) => visible(el) && (el.innerText?.trim() || el.matches('input, select, textarea, img'))
        && !el.closest('.sr-only') && !/absolute|fixed/.test(getComputedStyle(el).position) && getComputedStyle(el).display !== 'inline');
      for (let i = 1; i < parts.length; i++) {
        const a = parts[i - 1].getBoundingClientRect();
        const b = parts[i].getBoundingClientRect();
        const above = b.bottom <= a.top + 1 && b.left < a.right - 1;
        const sameRow = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > Math.min(a.height, b.height) / 2;
        if (above || (sameRow && b.right <= a.left + 1)) {
          add('1.3.2', `drawn before ${name(parts[i - 1])} but read after it: ${name(parts[i])}`);
          if ([parts[i - 1], parts[i]].every((el) => el.matches('a[href], button, input') || el.querySelector('a[href], button, input, select, textarea'))) add('2.4.3', `focus goes backwards from ${name(parts[i - 1])} to ${name(parts[i])}`);
        }
      }
    }
    for (const el of all('[tabindex]')) if (el.tabIndex > 0) add('2.4.3', `tabindex ${el.tabIndex} jumps the order: ${name(el)}`);

    for (const link of all('p a[href], li a[href], td a[href], dd a[href]')) {
      const around = link.parentElement;
      if (around.innerText.trim().length < link.innerText.trim().length + 12 || link.closest('nav, header, .btn') || link.matches('.btn')) continue;
      const s = getComputedStyle(link);
      const p = getComputedStyle(around);
      const marked = s.textDecorationLine.includes('underline') || parseFloat(s.borderBottomWidth) > 0 || s.fontWeight !== p.fontWeight || color(s.backgroundColor)[3] > 0.5;
      if (!marked && contrast(color(s.color), color(p.color)) < 3) add('1.4.1', `link told apart by color alone: ${name(link)}`);
    }

    const plain = (text) => text.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
    const shown = (el) => {
      const copy = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
      let text = '';
      while (copy.nextNode()) {
        const at = copy.currentNode.parentElement;
        if (visible(at) && !at.closest('.sr-only, svg')) text += ` ${copy.currentNode.textContent}`;
      }
      return plain(text);
    };
    for (const el of all('a[href], button, [role=tab], [role=menuitem], input, select, textarea, summary')) {
      const by = el.getAttribute('aria-labelledby');
      const given = by ? by.split(/\s+/).map((id) => document.getElementById(id)?.textContent || '').join(' ') : el.getAttribute('aria-label');
      const label = el.matches('input, select, textarea') ? [...(el.labels || [])].map(shown).join(' ') : shown(el);
      if (given && label.length > 1 && !plain(given).includes(label)) add('2.5.3', `shows "${label.slice(0, 50)}" but is named "${given.slice(0, 60)}"`);
    }

    // Common short words give a language away. A passage in another one must say so.
    for (const el of all('p, li, td, h1, h2, h3, h4, dd, blockquote, button, a, label, span')) {
      const text = [...el.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join(' ').trim();
      const found = words(text);
      const said = el.closest('[lang]')?.getAttribute('lang') || '';
      if (found && !said.toLowerCase().startsWith(found)) add('3.1.2', `reads as "${found}" but is marked "${said}": ${name(el)}`);
    }

    for (const el of all('input:not([type=hidden], [type=submit], [type=button]), select, textarea')) {
      const drawn = [...(el.labels || [])].some((l) => visible(l) && !l.matches('.sr-only') && shown(l))
        || (el.getAttribute('aria-labelledby') || '').split(/\s+/).some((id) => { const l = id && document.getElementById(id); return l && visible(l) && !l.closest('.sr-only'); });
      const searches = el.type === 'search' || /search|find|filter/i.test(`${el.getAttribute('aria-label')} ${el.placeholder}`);
      // A menu whose first choice says what it is for, and a box beside the name of what it selects
      const saysItself = (el.tagName === 'SELECT' && !el.value && el.selectedOptions[0]?.text.trim().length > 3)
        || (el.type === 'checkbox' && /^select\b/i.test(el.getAttribute('aria-label') || '') && el.parentElement.innerText.trim());
      if (!drawn && !searches && !saysItself && !el.closest('td, [role=toolbar], [role=group][aria-label], fieldset')) add('3.3.2', `no label that can be seen: ${name(el)}`);
      const marked = [...(el.labels || [])].some((l) => /\*|required/i.test(l.innerText)) || el.closest('fieldset')?.querySelector('legend')?.innerText.match(/\*|required/i);
      if (el.required && drawn && !marked && el.type !== 'radio') add('3.3.2', `required, but nothing shows it: ${name(el)}`);
    }
    return problems;
  });
}

const PURPOSES = [
  [/^(your )?(full )?name$|^name of requester|^your name/, ['name']],
  [/^(your )?first name/, ['given-name']],
  [/^(your )?last name/, ['family-name']],
  [/^(your |contact )?e ?mail( address)?( or username)?$/, ['email', 'username']],
  [/^(your |contact |mobile )?(phone|telephone)( number)?$/, ['tel', 'tel-national']],
  [/^(your )?(mailing |street |home )?address( line 1)?$/, ['street-address', 'address-line1']],
  [/^city$/, ['address-level2']],
  [/^state$/, ['address-level1']],
  [/^zip( code)?$/, ['postal-code']],
  [/^(your |current )?password$/, ['current-password', 'new-password']],
  [/^new password/, ['new-password']],
];

/** Fields that ask people about themselves say so in a way browsers can fill in. Staff type about others. */
export async function inputPurpose(page) {
  if (/^\/app\/(?!my-account|permits-apply|my-)/.test(new URL(page.url()).pathname) && !await page.locator('[data-about-you]').count()) return [];
  const fields = await page.evaluate(() => [...document.querySelectorAll('input:not([type=hidden], [type=checkbox], [type=radio], [type=file]), select')].filter(window.wcag.visible)
    .map((el) => ({ label: (el.labels?.[0]?.innerText || el.getAttribute('aria-label') || '').toLowerCase().replace(/\(.*?\)|[*:]|required|optional/g, ' ').replace(/[^a-z0-9]+/g, ' ').trim(), auto: el.autocomplete.split(' ').at(-1), type: el.type })));
  return fields.flatMap(({ label, auto, type }) => {
    const purpose = type === 'search' ? null : PURPOSES.find(([pattern]) => pattern.test(label));
    return purpose && !purpose[1].includes(auto) ? [{ criterion: '1.3.5', what: `"${label}" should be marked ${purpose[1][0]}, is "${auto}"` }] : [];
  });
}

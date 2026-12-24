/**
 * Accessibility-Tree Oracle (CDP), Live-Region Watcher, and Composited Contrast Helpers.
 * Shared by Playwright specs (12-15) and the standalone site-audit CLI (e2e/a11y-site-audit.mjs).
 */

/**
 * Inspect the full Chrome DevTools Protocol Accessibility Tree for structural
 * WCAG invariants: landmarks, single H1, heading hierarchy, accessible names,
 * and data-table header bindings.
 *
 * Returns { summary, issues, warnings }.
 */
export async function inspectAxTree(page, label = 'page') {
  const client = await page.context().newCDPSession(page);
  let nodes = [];
  try {
    const res = await client.send('Accessibility.getFullAXTree');
    nodes = res.nodes || [];
  } finally {
    await client.detach().catch(() => {});
  }

  const domAudit = await page.evaluate(() => {
    const headings = Array.from(document.querySelectorAll('h1,h2,h3,h4,h5,h6'))
      .filter((el) => {
        const s = getComputedStyle(el);
        return s.display !== 'none' && s.visibility !== 'hidden' && el.getClientRects().length > 0;
      })
      .map((el) => ({ level: Number(el.tagName[1]), text: (el.innerText || '').trim().slice(0, 80) }));

    const landmarks = {
      main: document.querySelectorAll('main, [role="main"]').length,
      nav: document.querySelectorAll('nav, [role="navigation"]').length,
      banner: document.querySelectorAll('header, [role="banner"]').length,
      contentinfo: document.querySelectorAll('footer, [role="contentinfo"]').length,
    };

    const tablesWithoutHeaders = [];
    for (const table of document.querySelectorAll('table')) {
      const s = getComputedStyle(table);
      if (s.display === 'none' || s.visibility === 'hidden' || table.getClientRects().length === 0) continue;
      if (table.getAttribute('role') === 'presentation' || table.getAttribute('role') === 'none') continue;
      const rows = table.querySelectorAll('tr').length;
      if (rows < 2) continue;
      const thCount = table.querySelectorAll('th, [role="columnheader"], [role="rowheader"]').length;
      if (thCount === 0) {
        tablesWithoutHeaders.push((table.getAttribute('aria-label') || table.caption?.innerText || 'untitled table').slice(0, 60));
      }
    }

    const liveRegions = document.querySelectorAll('[aria-live], [role="status"], [role="alert"], [role="log"]').length;
    const htmlLang = (document.documentElement.getAttribute('lang') || '').trim();
    const docTitle = (document.title || '').trim();

    return { headings, landmarks, tablesWithoutHeaders, liveRegions, htmlLang, docTitle };
  });

  const issues = [];
  const warnings = [];

  if (!domAudit.htmlLang) {
    issues.push(`${label}: missing <html lang> attribute (WCAG 3.1.1)`);
  }
  if (!domAudit.docTitle) {
    issues.push(`${label}: missing <title> text (WCAG 2.4.2)`);
  }
  if (domAudit.landmarks.main === 0) {
    issues.push(`${label}: missing <main> landmark (WCAG 1.3.1 / 2.4.1)`);
  }

  const h1s = domAudit.headings.filter((h) => h.level === 1);
  if (h1s.length === 0) {
    warnings.push(`${label}: no visible <h1> heading found`);
  } else if (h1s.length > 1) {
    warnings.push(`${label}: multiple visible <h1> headings (${h1s.length}): ${h1s.map((h) => h.text).join(' | ')}`);
  }

  for (let i = 1; i < domAudit.headings.length; i++) {
    const prev = domAudit.headings[i - 1];
    const curr = domAudit.headings[i];
    if (curr.level - prev.level > 1) {
      warnings.push(`${label}: skipped heading level h${prev.level} ("${prev.text}") -> h${curr.level} ("${curr.text}")`);
    }
  }

  for (const t of domAudit.tablesWithoutHeaders) {
    issues.push(`${label}: data table missing <th> headers (${t}) (WCAG 1.3.1)`);
  }

  const INTERACTIVE_ROLES = new Set([
    'button', 'link', 'textbox', 'combobox', 'checkbox', 'radio',
    'switch', 'slider', 'spinbutton', 'tab', 'menuitem', 'menuitemcheckbox', 'menuitemradio',
  ]);
  const unnamedControls = [];
  const suspiciousNames = [];
  for (const node of nodes) {
    if (node.ignored) continue;
    const role = node.role?.value;
    if (!role || !INTERACTIVE_ROLES.has(role)) continue;
    const name = String(node.name?.value || '').trim();
    if (!name) {
      unnamedControls.push(`${role} (nodeId=${node.nodeId})`);
    } else if (/^(click here|here|read more|learn more|button|link|untitled)$/i.test(name)) {
      suspiciousNames.push(`${role}:"${name}"`);
    }
  }

  if (unnamedControls.length > 0) {
    issues.push(`${label}: ${unnamedControls.length} interactive AX node(s) missing accessible name: ${unnamedControls.slice(0, 5).join(', ')}`);
  }
  if (suspiciousNames.length > 0) {
    warnings.push(`${label}: ambiguous accessible name(s): ${suspiciousNames.slice(0, 5).join(', ')}`);
  }

  return {
    label,
    summary: {
      axNodeCount: nodes.length,
      headingCount: domAudit.headings.length,
      h1Count: h1s.length,
      landmarks: domAudit.landmarks,
      liveRegionCount: domAudit.liveRegions,
      unnamedControlCount: unnamedControls.length,
      tableWithoutHeadersCount: domAudit.tablesWithoutHeaders.length,
      issueCount: issues.length,
      warningCount: warnings.length,
    },
    issues,
    warnings,
  };
}

/**
 * Install a MutationObserver recording all live-region announcements emitted
 * during subsequent interactions.
 */
export async function installLiveRegionWatcher(page) {
  await page.evaluate(() => {
    window.__a11yLiveEvents = [];
    const seen = new WeakMap();
    const record = (el) => {
      if (!(el instanceof Element)) return;
      const text = (el.textContent || '').trim().replace(/\s+/g, ' ');
      if (!text) return;
      if (seen.get(el) === text) return;
      seen.set(el, text);
      window.__a11yLiveEvents.push({
        role: el.getAttribute('role') || '',
        ariaLive: el.getAttribute('aria-live') || '',
        text: text.slice(0, 160),
        ts: Date.now(),
      });
    };
    const observer = new MutationObserver((mutations) => {
      for (const m of mutations) {
        const target = m.target instanceof Element ? m.target : m.target.parentElement;
        if (!target) continue;
        const live = target.closest('[aria-live], [role="status"], [role="alert"], [role="log"]');
        if (live) record(live);
      }
    });
    observer.observe(document.body, { childList: true, subtree: true, characterData: true });
    window.__a11yLiveObserver = observer;
  });
}

export async function readLiveRegionEvents(page) {
  return page.evaluate(() => Array.isArray(window.__a11yLiveEvents) ? window.__a11yLiveEvents.slice() : []);
}

/**
 * Run a real composited foreground-vs-background WCAG contrast audit over
 * visible text elements on the current page.
 */
export async function auditCompositedContrast(page, label = 'page', { maxElements = Infinity } = {}) {
  return page.evaluate(({ lbl, limit }) => {
    const parseColor = (str) => {
      if (!str || str === 'transparent') return null;
      const m = str.match(/rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)(?:[,/\s]+([\d.]+))?\s*\)/i);
      if (!m) return null;
      return { r: Number(m[1]), g: Number(m[2]), b: Number(m[3]), a: m[4] === undefined ? 1 : Number(m[4]) };
    };
    const blend = (top, bottom) => {
      const a = top.a + bottom.a * (1 - top.a);
      if (a === 0) return { r: 255, g: 255, b: 255, a: 1 };
      return {
        r: (top.r * top.a + bottom.r * bottom.a * (1 - top.a)) / a,
        g: (top.g * top.a + bottom.g * bottom.a * (1 - top.a)) / a,
        b: (top.b * top.a + bottom.b * bottom.a * (1 - top.a)) / a,
        a,
      };
    };
    const gradientStops = (bgImg) => {
      if (!bgImg || bgImg === 'none' || !bgImg.includes('gradient')) return null;
      const matches = bgImg.match(/rgba?\(\s*[\d.]+[,\s]+[\d.]+[,\s]+[\d.]+(?:[,/\s]+[\d.]+)?\s*\)|#[0-9a-fA-F]{3,8}/g);
      if (!matches || matches.length === 0) return null;
      const parsed = matches.map((tok) => {
        if (tok.startsWith('#')) {
          const h = tok.slice(1);
          if (h.length === 3) {
            return { r: parseInt(h[0] + h[0], 16), g: parseInt(h[1] + h[1], 16), b: parseInt(h[2] + h[2], 16), a: 1 };
          }
          if (h.length === 6 || h.length === 8) {
            return {
              r: parseInt(h.slice(0, 2), 16),
              g: parseInt(h.slice(2, 4), 16),
              b: parseInt(h.slice(4, 6), 16),
              a: h.length === 8 ? parseInt(h.slice(6, 8), 16) / 255 : 1,
            };
          }
        }
        return parseColor(tok);
      }).filter(Boolean);
      if (parsed.length === 0) return null;
      return parsed;
    };
    // Text can lie over any part of a gradient, so measure it on the darkest and on the lightest stop.
    const effectiveBg = (el, pick) => {
      const layers = [];
      let cur = el;
      while (cur && cur.nodeType === 1) {
        const cs = getComputedStyle(cur);
        const bg = parseColor(cs.backgroundColor);
        if (bg && bg.a > 0) {
          layers.push(bg);
          if (bg.a >= 0.99) break;
        }
        const grad = gradientStops(cs.backgroundImage)?.reduce((x, y) => (pick(luminance(x), luminance(y)) === luminance(x) ? x : y));
        if (grad && grad.a > 0) {
          layers.push(grad);
          if (grad.a >= 0.95) break;
        }
        cur = cur.parentElement;
      }
      let out = { r: 255, g: 255, b: 255, a: 1 };
      for (let i = layers.length - 1; i >= 0; i--) {
        out = blend(layers[i], out);
      }
      return out;
    };
    const luminance = ({ r, g, b }) => {
      const ch = [r, g, b].map((v) => {
        const s = v / 255;
        return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
      });
      return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2];
    };
    const contrastRatio = (c1, c2) => {
      const l1 = luminance(c1);
      const l2 = luminance(c2);
      return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
    };
    const hex = ({ r, g, b }) => '#' + [r, g, b].map((v) => Math.round(v).toString(16).padStart(2, '0')).join('');

    const failures = [];
    let checked = 0;
    const candidates = document.querySelectorAll('h1,h2,h3,h4,h5,h6,p,a,button,label,th,td,li,span,input,select,textarea');
    for (const el of candidates) {
      if (checked >= limit) break;
      const st = getComputedStyle(el);
      if (st.display === 'none' || st.visibility === 'hidden' || Number(st.opacity) < 0.05) continue;
      if (el.getAttribute('aria-hidden') === 'true') continue;
      const rect = el.getBoundingClientRect();
      if (rect.width < 2 || rect.height < 2) continue;
      // Check direct text nodes only (avoid double-counting containers)
      const directText = Array.from(el.childNodes)
        .filter((n) => n.nodeType === 3)
        .map((n) => n.textContent || '')
        .join('')
        .trim();
      const isControl = /^(INPUT|SELECT|TEXTAREA)$/.test(el.tagName);
      if (!directText && !isControl) continue;
      if (el.disabled || st.cursor === 'not-allowed') continue;

      const fg = parseColor(st.color);
      if (!fg || fg.a < 0.1) continue;
      const [{ bg, effFg, ratio }] = [Math.min, Math.max].map((pick) => {
        const under = effectiveBg(el, pick);
        const over = fg.a < 0.99 ? blend(fg, under) : fg;
        return { bg: under, effFg: over, ratio: contrastRatio(over, under) };
      }).sort((x, y) => x.ratio - y.ratio);

      const fontSize = parseFloat(st.fontSize) || 16;
      const fontWeight = parseInt(st.fontWeight, 10) || 400;
      const isLarge = fontSize >= 24 || (fontSize >= 18.66 && fontWeight >= 700);
      const threshold = isLarge ? 3.0 : 4.5;
      checked++;

      if (ratio < threshold) {
        failures.push({
          tag: el.tagName.toLowerCase(),
          text: (directText || el.getAttribute('aria-label') || el.getAttribute('placeholder') || '').slice(0, 50),
          fg: hex(effFg),
          bg: hex(bg),
          ratio: Number(ratio.toFixed(2)),
          required: threshold,
          fontSize,
        });
      }
    }
    return { label: lbl, checked, failureCount: failures.length, failures: failures.slice(0, 25) };
  }, { lbl: label, limit: maxElements });
}

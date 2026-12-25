/**
 * What only a reader can judge: whether words and pictures make sense. A script gathers it, an AI judge
 * answers once, and the answer is kept in answers.json, so that a test run needs no judge.
 */
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';

export const QUESTIONS = {
  '1.1.1': 'Does the text say what the picture shows or does?',
  '1.3.1': 'This text is short and stands out, but is not marked as a heading. Is that right?',
  '1.3.3': 'Can somebody follow this without seeing the shape, color, size or place of things?',
  '1.4.5': 'Is this picture free of words that could have been text? A logo may have words.',
  '2.4.2': 'Does the title say what the page is for?',
  '2.4.4': 'Is it clear where the link goes, from its words and what is around it?',
  '2.4.6': 'Do the headings and labels say what they are about?',
  '3.3.3': 'Does the message say how to put the problem right?',
};

/** Numbers, dates and codes change from run to run, and do not change the answer. */
const MONTHS = /\b(Jan|Feb|Mar|Apr|May|June?|July?|Aug|Sept?|Oct|Nov|Dec)([a-z]*)\b(?= #)/g;
const DAYS = /\b(Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day\b/g;
const steady = (text) => text.replace(/\b[A-Z]{2,5}-\d[\w-]*/g, '#').replace(/\d+/g, '#').replace(/# [AP]M\b/g, '#').replace(MONTHS, '#').replace(DAYS, '#').replace(/\s+/g, ' ').trim();
export const fingerprint = (item) => crypto.createHash('sha256').update(`${item.criterion}\n${steady(item.evidence)}`).digest('hex').slice(0, 16);

const FILE = path.join(import.meta.dirname, 'answers.json');
export const answers = () => (fs.existsSync(FILE) ? JSON.parse(fs.readFileSync(FILE, 'utf8')) : {});

/** Everything on the page that needs a judgment, as `{ criterion, evidence }`. */
export async function gather(page) {
  return page.evaluate(() => {
    const { name, visible } = window.wcag;
    const items = [];
    const add = (criterion, evidence) => { if (evidence.trim() && !items.some((i) => i.criterion === criterion && i.evidence === evidence)) items.push({ criterion, evidence }); };
    const all = (selector) => [...document.querySelectorAll(selector)].filter(visible);
    const text = (el) => (el.innerText || '').replace(/\s+/g, ' ').trim();
    const h1 = text(document.querySelector('main h1, h1') || document.body).slice(0, 80);

    add('2.4.2', `Title: ${document.title}\nMain heading: ${h1}`);
    for (const el of all('h1, h2, h3, h4, h5, h6')) {
      const after = [];
      for (let next = el.nextElementSibling || el.parentElement?.nextElementSibling; next && after.join(' ').length < 120; next = next.nextElementSibling) after.push(text(next));
      add('2.4.6', `On "${h1}", heading "${text(el)}", followed by: ${after.join(' ').slice(0, 140)}`);
    }
    for (const el of all('input:not([type=hidden]), select, textarea')) {
      const by = (node, attribute) => (node?.getAttribute(attribute) || '').split(/\s+/).map((id) => (id && document.getElementById(id)?.textContent) || '').join(' ').replace(/\s+/g, ' ').trim();
      const around = el.closest('fieldset, [role=group], [role=radiogroup]');
      const group = text(around?.querySelector('legend') || document.createElement('i')) || around?.getAttribute('aria-label') || by(around, 'aria-labelledby');
      const hint = by(el, 'aria-describedby').slice(0, 300);
      const label = by(el, 'aria-labelledby') || el.getAttribute('aria-label') || [...(el.labels || [])].map((l) => { const copy = l.cloneNode(true); copy.querySelectorAll('select, textarea').forEach((s) => s.remove()); return copy.textContent.replace(/\s+/g, ' ').trim(); }).join(' ') || name(el);
      add('2.4.6', `On "${h1}"${group ? `, group "${group}"` : ''}, ${el.type || el.tagName.toLowerCase()} field labeled "${label.slice(0, 120)}"${hint ? `, explained by "${hint}"` : ''}`);
    }
    for (const el of all('a[href]')) {
      const near = el.closest('li, td, p, dd, .card, section');  // a whole menu around a link explains nothing
      const words = el.getAttribute('aria-label') || text(el) || el.querySelector('img')?.alt || '';
      add('2.4.4', `Link "${words.slice(0, 120)}" in: ${text(near || el).slice(0, 160)}`);
    }
    for (const el of all('img')) {
      const file = el.src.startsWith('data:') || el.src.startsWith('blob:') ? 'a picture made by the page' : new URL(el.src).pathname;
      add('1.1.1', `Picture ${file}, described as "${el.alt}", near: ${text(el.parentElement?.parentElement || el).slice(0, 100)}`);
      add('1.4.5', `Picture ${file}, described as "${el.alt}"`);
    }
    for (const el of all('body *')) {
      const image = getComputedStyle(el).backgroundImage.match(/url\("?([^")]+)/)?.[1];
      if (image && !image.startsWith('data:')) add('1.4.5', `Background picture ${new URL(image, location.href).pathname}`);
    }
    for (const el of all('p, li, td, span, label, legend, div, small')) {
      const own = [...el.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join(' ').replace(/\s+/g, ' ').trim();
      if (/\b(left|right|top|bottom|above|below|beside|next to|round|square|circle|red|green|blue|yellow|orange|gr[ae]y|colou?red|highlighted|bold|larger|smaller)\b/i.test(own)) add('1.3.3', text(el).slice(0, 300));
    }
    // Short, heavy or large words on a line of their own, with more after them.
    const body = parseFloat(getComputedStyle(document.body).fontSize);
    for (const el of all('main p, main div, main span, main strong, main b')) {
      const own = text(el);
      const s = getComputedStyle(el);
      if (!own || own.length > 60 || el.children.length || el.closest('h1, h2, h3, h4, h5, h6, button, a, label, legend, th, td, dt, li, summary, caption, [role=tab], .badge, svg, [role=status]')) continue;
      // Words that name the group they stand over are tied to it already.
      const over = el.closest('[role=group], [role=radiogroup], [role=region], section[aria-label], section[aria-labelledby]');
      if (over && (over.getAttribute('aria-label')?.trim() === own || (el.id && over.getAttribute('aria-labelledby')?.split(/\s+/).includes(el.id)))) continue;
      const box = el.getBoundingClientRect();
      const alone = s.display !== 'inline' || el.parentElement.getBoundingClientRect().height < box.height * 1.6;
      if (alone && (Number(s.fontWeight) >= 600 || parseFloat(s.fontSize) > body * 1.2)) add('1.3.1', `On "${h1}": "${own}" (weight ${s.fontWeight}, ${s.fontSize}), followed by: ${text(el.nextElementSibling || el.parentElement?.nextElementSibling || document.createElement('i')).slice(0, 80)}`);
    }
    return items;
  });
}

/** The problems among these items: answers that say no, and items nobody has judged. */
export function judge(items) {
  const known = answers();
  const problems = [];
  const waiting = [];
  const ids = items.map(fingerprint);
  for (const item of items) {
    const answer = known[fingerprint(item)];
    if (!answer) waiting.push({ id: fingerprint(item), ...item });
    else if (!answer.pass) problems.push({ criterion: item.criterion, what: `${answer.why}: ${item.evidence.slice(0, 160)}` });
  }
  return { problems, waiting, ids };
}

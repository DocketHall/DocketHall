/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU Affero General Public License for more details.
 *
 * You should have received a copy of the GNU Affero General Public License
 * along with this program.  If not, see <https://www.gnu.org/licenses/>.
 */

import React, { useEffect, useId, useLayoutEffect, useRef, useState } from 'react';
import { NOT_CONFIRMED, fieldFromLoc, fieldNameFromLoc, formatApiError, plainValidationMessage } from './http.js';
import { URL_PUSHED_EVENT } from './router.js';

const FOCUS_DELAY = 150;  // ms

type Control = HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement;

/** What an ApiError, an Error or a string may carry. */
type Thrown = { message?: string; detail?: unknown } | null | undefined;

interface ValidationItem {
  loc?: (string | number)[];
  msg?: string;
}

/** Field names the server blamed, from a FastAPI `detail[].loc` list. */
export function errorFields(error: unknown) {
  const detail = (error as Thrown)?.detail;
  if (!Array.isArray(detail)) return [];
  return (detail as (ValidationItem | null | undefined)[]) // a FastAPI 422 body
    .map((d) => {
      const name = fieldFromLoc(d?.loc);
      if (!name) return null;
      const { text, stock } = plainValidationMessage(d!.msg!); // it has a loc, so it is there
      return { name, message: text, stock, fallbackLabel: fieldNameFromLoc(d!.loc) };
    })
    .filter((item) => item !== null);
}

function findControl(form: Element, name: string, id?: string): HTMLElement | null {
  if (id) return document.getElementById(id);
  return [...form.querySelectorAll<Control>('input, select, textarea')].find(
    (el) => el.name === name || el.dataset.field === name || el.id === name,
  ) || null;
}

/** The question that a group of choices answers, which is not what is written beside its first choice. */
function groupQuestion(el: HTMLElement | null) {
  const group = el?.matches('[type="radio"], [type="checkbox"]') ? el.closest('fieldset') : null;
  if (!group) return '';
  return group.querySelector(':not([type="radio"], [type="checkbox"]):is(input, select, textarea)') ? '' : group.querySelector('legend')?.textContent;
}

/** What the person sees beside a control, without its "required" or "optional" marker. */
function visibleLabel(el: HTMLElement | null) {
  const text = groupQuestion(el) || (el as Control | null)?.labels?.[0]?.textContent || el?.getAttribute?.('aria-label') || '';
  return text.replace(/\((required|optional)\)/gi, '').replace(/\*/g, '').replace(/\s+/g, ' ').trim();
}

/**
 * Persistent error summary for a form (WCAG 3.3.1 and 3.3.3). Place it inside the <form> (or
 * the element that wraps the fields). Every blamed control is marked and the first is focused.
 * When the text is the server's validation list, each field gets its own line, which starts
 * with the field's visible label and is that control's description. An error whose `message`
 * the caller wrote shows that message; one that names no field marks nothing.
 *
 * The message goes once it is out of date: when every blamed control was changed (or anything was, if none
 * is blamed), at the next attempt, and when somebody opens another tab or page. A plain string goes only
 * for the last reason, since the same string set again would not be seen as a new answer.
 *
 * `error` is an ApiError, Error or string; `fields` maps API field names to element ids. Set `takeFocus` to false for
 * what was sent without a press, such as an autosave: the person may be typing. The message is still announced.
 */
export default function FormError({ error, fields, takeFocus = true }: {
  error?: unknown; fields?: Record<string, string>; takeFocus?: boolean;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const id = useId();
  const thrown = error as Thrown; // whatever was caught: every property is checked before use
  const [outdated, setOutdated] = useState<unknown>(null);
  // The same words may be the answer to a later attempt too.
  if (!error && outdated) setOutdated(null);
  const hidden = Boolean(error) && outdated === error;
  const text = typeof error === 'string' ? error : thrown?.message || '';
  const message = hidden || text === NOT_CONFIRMED ? '' : text;
  useEffect(() => {
    if (!hidden) return undefined;
    const again = () => setOutdated((was: unknown) => (typeof was === 'string' ? null : was));
    document.addEventListener('submit', again, true);
    return () => document.removeEventListener('submit', again, true);
  }, [hidden]);
  const fieldsRef = useRef(fields);
  const focusRef = useRef<HTMLElement | null>(null);
  useLayoutEffect(() => { fieldsRef.current = fields; });
  // A caller that wrote its own sentence keeps it, and the field list only marks the controls.
  // The lines replace the text only when the text is the server's list, joined.
  const ownWords = !Array.isArray(thrown?.detail) || message !== formatApiError({ detail: thrown.detail });
  const lines = ownWords ? [] : errorFields(error).map((item, index) => ({ ...item, index })).filter((item) => item.message);

  // Before the message is on screen, so that nobody meets it while the fields still look right.
  useLayoutEffect(() => {
    const box = ref.current;
    if (!error || !box) return undefined;
    const form = box.closest('form') || box.parentElement!; // the box is on the page
    const blamed = errorFields(error);
    const firstLine = box.querySelector('[data-error-line]');
    const marked: [HTMLElement, string][] = [];
    const prefixes: Element[] = [];
    blamed.forEach((item, index) => {
      const el = findControl(form, item.name, fieldsRef.current?.[item.name]);
      const line = box.querySelector(`[data-error-line="${index}"]`);
      const prefix = line?.querySelector('[data-error-label]');
      const label = visibleLabel(el) || (item.stock ? item.fallbackLabel : '');
      // "Longitude: Longitude must be…" says it twice.
      if (prefix && label && !item.message.toLowerCase().startsWith(label.toLowerCase())) {
        prefix.textContent = `${label}:`;
        prefixes.push(prefix);
      }
      if (!el) return;
      // A field blamed without words of its own (the second of a pair) is described by the first line.
      const describedBy = line?.id || firstLine?.id || id;
      const before = el.getAttribute('aria-describedby') || '';
      el.setAttribute('aria-invalid', 'true');
      el.setAttribute('aria-describedby', `${before} ${describedBy}`.trim());
      marked.push([el, before]);
    });
    focusRef.current = marked[0]?.[0] || box;
    const unmark = ([el, before]: [HTMLElement, string]) => {
      el.removeAttribute('aria-invalid');
      if (before) el.setAttribute('aria-describedby', before);
      else el.removeAttribute('aria-describedby');
    };
    const stillWrong = new Set(marked);
    const plain = typeof error === 'string';
    // While typing, not on leaving the field: a press on Save would then move Save away from the pointer.
    const onInput = (e: Event) => {
      for (const field of stillWrong) {
        if (field[0] !== e.target) continue;
        unmark(field);
        stillWrong.delete(field);
      }
      if (!stillWrong.size && !plain) setOutdated(error);
    };
    const onAttempt = () => { if (!plain) setOutdated(error); };
    const onLeave = () => setOutdated(error);
    form.addEventListener('input', onInput);
    form.addEventListener('submit', onAttempt);
    window.addEventListener(URL_PUSHED_EVENT, onLeave);
    window.addEventListener('popstate', onLeave);
    return () => {
      form.removeEventListener('input', onInput);
      form.removeEventListener('submit', onAttempt);
      window.removeEventListener(URL_PUSHED_EVENT, onLeave);
      window.removeEventListener('popstate', onLeave);
      for (const prefix of prefixes) prefix.textContent = '';
      marked.forEach(unmark);
    };
  }, [error, id, hidden]);
  useEffect(() => {
    if (!error || !takeFocus || !ref.current) return undefined;
    // When the message and the focus come together, VoiceOver sometimes drops the message.
    const before = document.activeElement;
    const timer = setTimeout(() => {
      // Somebody who has already moved on stays there. The button they pressed may be gone.
      if (document.activeElement === before || document.activeElement === document.body) focusRef.current?.focus();
    }, FOCUS_DELAY);
    return () => clearTimeout(timer);
  }, [error, id, takeFocus]);

  if (!message) return null;
  if (!lines.length) {
    return (
      <div ref={ref} id={id} className="form-error" role="alert" tabIndex={-1}>
        {message}
      </div>
    );
  }
  return (
    <div ref={ref} id={id} className="form-error" role="alert" tabIndex={-1}>
      {lines.length > 1 && <p className="form-error-count">Please fix {lines.length} things:</p>}
      <ul className="form-error-list">
        {lines.map((line) => (
          <li key={line.index} id={`${id}-${line.index}`} data-error-line={line.index}>
            <span data-error-label="" />{' '}{line.message}
          </li>
        ))}
      </ul>
    </div>
  );
}

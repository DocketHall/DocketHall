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

import React, { useEffect, useId, useLayoutEffect, useRef } from 'react';
import { fieldNameFromLoc, formatApiError, plainValidationMessage } from './http.js';

const FOCUS_DELAY = 150;  // ms

/** Field names the server blamed, from a FastAPI `detail[].loc` list. */
export function errorFields(error) {
  const detail = error?.detail;
  if (!Array.isArray(detail)) return [];
  return detail
    .map((d) => {
      const loc = (d?.loc || []).filter((part) => typeof part === 'string' && part !== 'body' && part !== 'query');
      if (!loc.length) return null;
      const { text, stock } = plainValidationMessage(d.msg);
      return { name: loc[loc.length - 1], message: text, stock, fallbackLabel: fieldNameFromLoc(d.loc) };
    })
    .filter(Boolean);
}

function findControl(form, name, id) {
  if (id) return document.getElementById(id);
  return [...form.querySelectorAll('input, select, textarea')].find(
    (el) => el.name === name || el.dataset.field === name || el.id === name,
  ) || null;
}

/** What the person sees beside a control, without its "required" or "optional" marker. */
function visibleLabel(el) {
  const text = el?.labels?.[0]?.textContent || el?.getAttribute?.('aria-label') || '';
  return text.replace(/\((required|optional)\)/gi, '').replace(/\*/g, '').replace(/\s+/g, ' ').trim();
}

/**
 * Persistent error summary for a form (WCAG 3.3.1 and 3.3.3). Place it inside the <form> (or
 * the element that wraps the fields). Every blamed control is marked and the first is focused.
 * When the text is the server's validation list, each field gets its own line, which starts
 * with the field's visible label and is that control's description. An error whose `message`
 * the caller wrote shows that message; one that names no field marks nothing.
 *
 * @param {{ error: any, fields?: Record<string, string> }} props
 *   `error` is an ApiError, Error or string; `fields` maps API field names to element ids.
 */
export default function FormError({ error, fields }) {
  const ref = useRef(null);
  const id = useId();
  const message = typeof error === 'string' ? error : error?.message || '';
  const fieldsRef = useRef(fields);
  const focusRef = useRef(/** @type {HTMLElement | null} */ (null));
  useLayoutEffect(() => { fieldsRef.current = fields; });
  // A caller that wrote its own sentence keeps it, and the field list only marks the controls.
  // The lines replace the text only when the text is the server's list, joined.
  const ownWords = !Array.isArray(error?.detail) || message !== formatApiError({ detail: error.detail });
  const lines = ownWords ? [] : errorFields(error).map((item, index) => ({ ...item, index })).filter((item) => item.message);

  // Before the message is on screen, so that nobody meets it while the fields still look right.
  useLayoutEffect(() => {
    const box = ref.current;
    if (!error || !box) return undefined;
    const form = box.closest('form') || box.parentElement;
    const blamed = errorFields(error);
    const firstLine = box.querySelector('[data-error-line]');
    const marked = [];
    const prefixes = [];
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
    return () => {
      for (const prefix of prefixes) prefix.textContent = '';
      for (const [el, before] of marked) {
        el.removeAttribute('aria-invalid');
        if (before) el.setAttribute('aria-describedby', before);
        else el.removeAttribute('aria-describedby');
      }
    };
  }, [error, id]);
  useEffect(() => {
    if (!error || !ref.current) return undefined;
    // When the message and the focus come together, VoiceOver sometimes drops the message.
    const before = document.activeElement;
    const timer = setTimeout(() => {
      // Somebody who has already moved on stays there. The button they pressed may be gone.
      if (document.activeElement === before || document.activeElement === document.body) focusRef.current?.focus();
    }, FOCUS_DELAY);
    return () => clearTimeout(timer);
  }, [error, id]);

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

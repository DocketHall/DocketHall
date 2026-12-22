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

import React, { useEffect, useId, useRef } from 'react';

/** Field names the server blamed, from a FastAPI `detail[].loc` list. */
export function errorFields(error) {
  const detail = error?.detail;
  if (!Array.isArray(detail)) return [];
  return detail
    .map((d) => {
      const loc = (d?.loc || []).filter((part) => typeof part === 'string' && part !== 'body' && part !== 'query');
      return loc.length ? { name: loc[loc.length - 1], message: String(d.msg || '').replace(/^Value error,\s*/i, '') } : null;
    })
    .filter(Boolean);
}

function findControl(form, name, id) {
  if (id) return document.getElementById(id);
  return [...form.querySelectorAll('input, select, textarea')].find(
    (el) => el.name === name || el.dataset.field === name || el.id === name,
  ) || null;
}

/**
 * Persistent error summary for a form (WCAG 3.3.1). Place it inside the <form> (or the
 * element that wraps the fields). Server field errors mark and focus the matching
 * control; errors that name no field mark nothing.
 *
 * @param {{ error: any, fields?: Record<string, string> }} props
 *   `error` is an ApiError, Error or string; `fields` maps API field names to element ids.
 */
export default function FormError({ error, fields }) {
  const ref = useRef(null);
  const id = useId();
  const message = typeof error === 'string' ? error : error?.message || '';
  const fieldsRef = useRef(fields);
  useEffect(() => { fieldsRef.current = fields; });

  useEffect(() => {
    const box = ref.current;
    if (!error || !box) return undefined;
    const form = box.closest('form') || box.parentElement;
    const marked = [];
    for (const { name } of errorFields(error)) {
      const el = findControl(form, name, fieldsRef.current?.[name]);
      if (!el) continue;
      const before = el.getAttribute('aria-describedby') || '';
      el.setAttribute('aria-invalid', 'true');
      el.setAttribute('aria-describedby', `${before} ${id}`.trim());
      marked.push([el, before]);
    }
    (marked[0]?.[0] || box).focus();
    return () => {
      for (const [el, before] of marked) {
        el.removeAttribute('aria-invalid');
        if (before) el.setAttribute('aria-describedby', before);
        else el.removeAttribute('aria-describedby');
      }
    };
  }, [error, id]);

  if (!message) return null;
  return (
    <div ref={ref} id={id} className="form-error" role="alert" tabIndex={-1}>
      {message}
    </div>
  );
}

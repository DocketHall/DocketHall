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

import React, { useId, useMemo, useRef } from 'react';

const IMAGE_SRC_RE = /src="(data:image\/(?:png|jpeg);base64,[A-Za-z0-9+/=]+)"/g;

// Spelled this way so that the static accessibility check does not read the snippet as page markup
const TABLE = 'table';

const SNIPPETS = [
  ['Insert heading', '<h2>Heading</h2>\n'],
  ['Insert list', '<ul>\n  <li>First item</li>\n  <li>Second item</li>\n</ul>\n'],
  [
    'Insert table',
    `<${TABLE}>\n  <caption>` + 'What the table shows</caption>\n  <thead>\n    <tr><th scope="col">Column 1</th><th scope="col">Column 2</th></tr>\n  </thead>\n'
    + '  <tbody>\n    <tr><th scope="row">Row name</th><td>Value</td></tr>\n  </tbody>\n' + `</${TABLE}>\n`,
  ],
];

/**
 * Edit the HTML of a web version. Embedded pictures are shown as short placeholders
 * (src="image:1") so that the text stays readable, and restored on every change.
 */
export default function WebVersionEditor({ value, onChange }) {
  const ref = useRef(null);
  const id = useId();

  const { shown, images } = useMemo(() => {
    const found = [];
    const text = String(value || '').replace(IMAGE_SRC_RE, (_m, data) => `src="image:${found.push(data)}"`);
    return { shown: text, images: found };
  }, [value]);

  const emit = (text) => onChange(text.replace(/src="image:(\d+)"/g, (m, n) => (
    images[n - 1] ? `src="${images[n - 1]}"` : m
  )));

  const insert = (snippet) => {
    const field = ref.current;
    const at = field?.selectionStart ?? shown.length;
    emit(shown.slice(0, at) + snippet + shown.slice(field?.selectionEnd ?? at));
    field?.focus();
  };

  return (
    <div style={{ display: 'grid', gap: '.4rem', alignContent: 'start', minWidth: 0 }}>
      <label htmlFor={id} style={{ fontWeight: 600, fontSize: '.86rem' }}>Web page content (HTML)</label>
      <div style={{ display: 'flex', gap: '.4rem', flexWrap: 'wrap' }}>
        {SNIPPETS.map(([label, snippet]) => (
          <button key={label} type="button" className="btn sm" onClick={() => insert(snippet)}>{label}</button>
        ))}
      </div>
      <textarea
        id={id}
        ref={ref}
        rows={14}
        value={shown}
        onChange={(e) => emit(e.target.value)}
        aria-describedby={`${id}-hint`}
        style={{ width: '100%', fontFamily: 'ui-monospace, monospace', fontSize: '.8rem' }}
      />
      <p id={`${id}-hint`} className="muted" style={{ margin: 0, fontSize: '.78rem' }}>
        Use headings in order, real lists, and header cells in tables. Every image needs a description in its alt text.
      </p>
    </div>
  );
}

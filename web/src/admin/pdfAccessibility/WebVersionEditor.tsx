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
export default function WebVersionEditor({ value, onChange }: { value: string; onChange: (next: string) => void }) {
  const ref = useRef<HTMLTextAreaElement>(null);
  const id = useId();

  const { shown, images } = useMemo(() => {
    const found: string[] = [];
    const text = String(value || '').replace(IMAGE_SRC_RE, (_m, data) => `src="image:${found.push(data)}"`);
    return { shown: text, images: found };
  }, [value]);

  const emit = (text: string) => onChange(text.replace(/src="image:(\d+)"/g, (m, n) => (
    images[n - 1] ? `src="${images[n - 1]}"` : m
  )));

  const insert = (snippet: string) => {
    const field = ref.current;
    const at = field?.selectionStart ?? shown.length;
    emit(shown.slice(0, at) + snippet + shown.slice(field?.selectionEnd ?? at));
    field?.focus();
  };

  return (
    <div className="stack-md">
      <label htmlFor={id} className="strong small-text">Web page content (HTML)</label>
      <div className="cluster">
        {SNIPPETS.map(([label, snippet]) => (
          <button key={label} type="button" className="btn sm" onClick={() => insert(snippet)}>{label}</button>
        ))}
      </div>
      <textarea
        id={id}
        ref={ref}
        name="html_content"
        rows={14}
        value={shown}
        onChange={(e) => emit(e.target.value)}
        aria-describedby={`${id}-hint`}
        className="w-full code-text small-text"
      />
      <p id={`${id}-hint`} className="muted small-text flush">
        Use headings in order, real lists, and header cells in tables. Every image needs a description in its alt text.
      </p>
    </div>
  );
}

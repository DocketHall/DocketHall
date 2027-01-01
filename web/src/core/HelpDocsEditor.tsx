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

/* The form for writing or changing a help guide. */

import React from 'react';
import type { Ref } from 'react';
import { api } from './api.js';
import BusyButton from './BusyButton.jsx';
import Field from './Field.jsx';
import Form from './Form.jsx';
import { useAppForm } from './form.js';
import { AUDIENCE_LABELS } from './HelpDocsAudiences.js';
import type { HelpGuide } from './componentTypes.js';
import type { HelpGuideOut } from './apiTypes/index.js';

/** What the fields hold for a guide, or for a new one. */
const formOf = (guide: HelpGuide | null) => ({
  slug: guide?.slug || '',
  title: guide?.title || '',
  category: guide?.category || 'General',
  audience: guide?.audience || 'all',
  sort_order: String(guide?.sort_order ?? 100),
  body: guide?.body || '',
  is_published: guide?.is_published !== false,
});

interface HelpDocsEditorProps {
  editingGuide: HelpGuide | null;
  headingRef?: Ref<HTMLHeadingElement>;
  onSaved: (guide: HelpGuideOut) => unknown;
  onCancel: () => void;
}

export default function HelpDocsEditor({ editingGuide, headingRef, onSaved, onCancel }: HelpDocsEditorProps) {
  const form = useAppForm({
    values: formOf(editingGuide),
    send: (values, { opened }) => {
      const body = JSON.stringify({ ...values, sort_order: values.sort_order.trim() === '' ? 100 : Number(values.sort_order) });
      return editingGuide
        ? api<HelpGuideOut>(`/api/docs/${editingGuide.slug}`, { method: 'PUT', body, opened })
        : api<HelpGuideOut>('/api/docs', { method: 'POST', body });
    },
    done: onSaved,
  });
  return (
    <Form of={form}>
      <h2 ref={headingRef} className="flush-top">{editingGuide ? 'Edit Guide' : 'New Guide'}</h2>
      <div className="row gap-below">
        <Field label="Title" className="field-main" required>
          <input
            id="doc-title"
            {...form.register('title')}
          />
        </Field>
        <div className="field field-sm">
          <label htmlFor="doc-category">Category</label>
          <input
            id="doc-category"
            {...form.register('category')}
          />
        </div>
      </div>
      <div className="row gap-below">
        <div className="field field-sm">
          <label htmlFor="doc-audience">Audience</label>
          <select
            id="doc-audience"
            {...form.register('audience')}
          >
            {Object.entries(AUDIENCE_LABELS).map(([k, v]) => (
              <option key={k} value={k}>{v}</option>
            ))}
          </select>
        </div>
        <div className="field field-sm">
          <label htmlFor="doc-slug">Slug (optional)</label>
          <input
            id="doc-slug"
            placeholder="auto-generated"
            readOnly={Boolean(editingGuide) && editingGuide?.source !== 'city'}
            {...form.register('slug')}
          />
        </div>
        <div className="field input-xs">
          <label htmlFor="doc-order">Order</label>
          <input
            id="doc-order"
            type="number"
            {...form.register('sort_order')}
          />
        </div>
      </div>
      <div className="field gap-below">
        <label htmlFor="doc-body">Content (Markdown: ## headings, lists, tables, **bold**, [links](https://...), [another guide](guide-slug.md))</label>
        <textarea
          id="doc-body"
          rows={14}
          {...form.register('body')}
        />
      </div>
      <label className="icon-row clickable gap-below">
        <input type="checkbox" {...form.register('is_published')} />
        <span>Published</span>
      </label>
      <div className="actions">
        <BusyButton type="submit" className="btn primary" busy={form.busy}>{form.busy ? 'Saving…' : 'Save Guide'}</BusyButton>
        <button type="button" className="btn" onClick={onCancel}>Cancel</button>
      </div>
    </Form>
  );
}

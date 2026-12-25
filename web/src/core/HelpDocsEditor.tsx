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

/* The form for writing or changing a help guide. The page holds what has been typed. */

import React from 'react';
import type { FormEvent, Ref } from 'react';
import type { GuideForm, HelpGuide, Setter } from './componentTypes.js';
import BusyButton from './BusyButton.jsx';
import FormError from './FormError.jsx';
import RequiredMark from './RequiredMark.jsx';
import { AUDIENCE_LABELS } from './HelpDocsAudiences.js';

interface HelpDocsEditorProps {
  form: GuideForm;
  setForm: Setter<GuideForm>;
  editingGuide?: HelpGuide | null;
  saving: boolean;
  saveError?: unknown;
  headingRef?: Ref<HTMLHeadingElement>;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
  onCancel: () => void;
}

export default function HelpDocsEditor({ form, setForm, editingGuide, saving, saveError, headingRef, onSubmit, onCancel }: HelpDocsEditorProps) {
  return (
    <form onSubmit={onSubmit}>
      <FormError error={saveError} fields={{ title: 'doc-title', category: 'doc-category', audience: 'doc-audience', slug: 'doc-slug', sort_order: 'doc-order', body: 'doc-body' }} />
      <h2 ref={headingRef} className="flush-top">{editingGuide ? 'Edit Guide' : 'New Guide'}</h2>
      <div className="row gap-below">
        <div className="field field-main">
          <label htmlFor="doc-title">Title<RequiredMark /></label>
          <input
            id="doc-title"
            required
            value={form.title}
            onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, title: value })); }}
          />
        </div>
        <div className="field field-sm">
          <label htmlFor="doc-category">Category</label>
          <input
            id="doc-category"
            value={form.category}
            onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, category: value })); }}
          />
        </div>
      </div>
      <div className="row gap-below">
        <div className="field field-sm">
          <label htmlFor="doc-audience">Audience</label>
          <select
            id="doc-audience"
            value={form.audience}
            onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, audience: value })); }}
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
            disabled={Boolean(editingGuide) && editingGuide?.source !== 'city'}
            value={form.slug}
            onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, slug: value })); }}
          />
        </div>
        <div className="field input-xs">
          <label htmlFor="doc-order">Order</label>
          <input
            id="doc-order"
            type="number"
            value={form.sort_order}
            onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, sort_order: value })); }}
          />
        </div>
      </div>
      <div className="field gap-below">
        <label htmlFor="doc-body">Content (Markdown: ## headings, lists, tables, **bold**, [links](https://...), [another guide](guide-slug.md))</label>
        <textarea
          id="doc-body"
          rows={14}
          value={form.body}
          onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, body: value })); }}
        />
      </div>
      <label className="icon-row clickable gap-below">
        <input
          type="checkbox"

          checked={form.is_published}
          onChange={(e) => { const { checked } = e.target; setForm(f => ({ ...f, is_published: checked })); }}
        />
        <span>Published</span>
      </label>
      <div className="actions">
        <BusyButton type="submit" className="btn primary" busy={saving}>{saving ? 'Saving…' : 'Save Guide'}</BusyButton>
        <button type="button" className="btn" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}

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

import React from 'react';
import Field from '../../../core/Field.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import Form from '../../../core/Form.jsx';
import { api } from '../../../core/api.js';
import { useAppForm } from '../../../core/form.js';
import { refresh } from '../../../core/loaded.js';
import type { ShowToast } from '../../../core/toast.jsx';
import type { CodeChapter } from '../types.js';
import type { SavedChapterOut } from '../../../core/apiTypes/index.js';

const BLANK = { code_prefix: '', title: '' };

/** Kept by the page, whose addresses are under `within`, so what was typed survives a switch of tab. */
interface AddChapterOptions {
  within: string;
  allChapters: CodeChapter[];
  showToast: ShowToast;
}

export const useAddChapterForm = ({ within, allChapters, showToast }: AddChapterOptions) => useAppForm({
  values: BLANK,
  blankAfter: true,
  within,
  send: ({ code_prefix, title }) => api<SavedChapterOut>('/api/codification/chapters', {
    method: 'POST',
    body: JSON.stringify({ code_prefix: code_prefix.trim(), title: title.trim(), sort_order: allChapters.length + 1 }),
  }),
  done: () => {
    showToast('Chapter added', 'ok');
    return refresh('/api/codification');
  },
});

export type ChapterForm = ReturnType<typeof useAddChapterForm>;

export default function AddChapterForm({ form }: { form: ChapterForm }) {
  return (
    <Form of={form} className="row row-end">
      <Field label="Chapter Prefix" className="min-xs" required>
        <input id="codificationadminpage-chapter-prefix" placeholder="e.g. 10XX" {...form.register('code_prefix')} />
      </Field>
      <Field label="New Chapter Title" className="field-main" required>
        <input id="codificationadminpage-new-chapter-title" placeholder="e.g. Environmental Regulations" {...form.register('title')} />
      </Field>
      <BusyButton type="submit" className="btn sm primary" busy={form.busy}>{form.busy ? 'Adding…' : 'Add Chapter'}</BusyButton>
    </Form>
  );
}

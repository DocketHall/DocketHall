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

import React, { useState } from 'react';
import Field from '../../../core/Field.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import Form from '../../../core/Form.jsx';
import { api } from '../../../core/api.js';
import { useAppForm } from '../../../core/form.js';
import { refresh } from '../../../core/loaded.js';
import { flattenTreeSections } from '../codeHelpers.jsx';
import { chapterOrFirst } from './useSelection.js';
import type { ShowToast } from '../../../core/toast.jsx';
import type { CodeChapter } from '../types.js';
import type { CodeSectionAddedOut } from '../../../core/apiTypes/index.js';

const BLANK = { section_number: '', title: '' };

/** Kept by the page, whose addresses are under `within`, so what was typed survives a switch of tab. */
interface AddSectionOptions {
  within: string;
  allChapters: CodeChapter[];
  showToast: ShowToast;
}

export function useAddSectionForm({ within, allChapters, showToast }: AddSectionOptions) {
  // Where sections go is not typing to lose, and stays for the next one.
  const [chosen, setPlace] = useState({ chapter_id: '', parent_id: '' });
  const chapter_id = chapterOrFirst(chosen.chapter_id, allChapters);
  const place = { chapter_id, parent_id: chosen.chapter_id === chapter_id ? chosen.parent_id : '' };
  const [warnings, setWarnings] = useState<string[]>([]);
  const form = useAppForm({
    values: BLANK,
    blankAfter: true,
    within,
    send: ({ section_number, title }) => {
      setWarnings([]);
      return api<CodeSectionAddedOut>('/api/codification/sections', {
        method: 'POST',
        body: JSON.stringify({
          chapter_id: Number(place.chapter_id),
          parent_id: place.parent_id ? Number(place.parent_id) : null,
          section_number: section_number.trim(),
          title: title.trim(),
        }),
      });
    },
    done: (created) => {
      setWarnings(created?.warnings || []);
      showToast('Section added as a draft. Open it to add the text and publish it.', 'ok');
      return refresh('/api/codification');
    },
  });
  return { form, place, setPlace, warnings };
}

export type SectionAddForm = ReturnType<typeof useAddSectionForm>;

export default function AddSectionForm({ form, place, setPlace, warnings, allChapters }: SectionAddForm & { allChapters: CodeChapter[] }) {
  const chapter = allChapters.find((c) => String(c.id) === place.chapter_id);
  const parentCandidates = chapter ? flattenTreeSections(chapter.sections || [], chapter, []) : [];

  return (
    <Form of={form} className="row row-end">
      {warnings.length > 0 && (
        <div role="status" className="box-pad box-warn full-basis">
          <strong>Saved, but check these:</strong> {warnings.join(' ')}
        </div>
      )}
      <div className="field min-sm">
        <label htmlFor="codificationadminpage-chapter">Chapter</label>
        <select id="codificationadminpage-chapter" name="chapter_id" value={place.chapter_id} onChange={(e) => setPlace({ chapter_id: e.target.value, parent_id: '' })}>
          {allChapters.map(c => <option key={c.id} value={c.id}>{c.code_prefix} — {c.title}</option>)}
        </select>
      </div>
      <div className="field min-sm">
        <label htmlFor="codificationadminpage-parent-section-optional">Parent Section (optional)</label>
        <select id="codificationadminpage-parent-section-optional" name="parent_id" value={place.parent_id} onChange={(e) => setPlace({ ...place, parent_id: e.target.value })}>
          <option value="">Top-level section</option>
          {parentCandidates.map((p) => (
            <option key={p.id} value={p.id}>
              {`${'— '.repeat(p.ancestors?.length || 0)}${p.section_number} ${p.title}`}
            </option>
          ))}
        </select>
      </div>
      <Field label="Section #" className="min-xs" required>
        <input id="codificationadminpage-section" placeholder="e.g. 101.010" {...form.register('section_number')} />
      </Field>
      <Field label="New Section Title" className="field-main" required>
        <input id="codificationadminpage-new-section-title" placeholder="e.g. Stormwater Runoff" {...form.register('title')} />
      </Field>
      <BusyButton type="submit" className="btn sm primary" busy={form.busy}>{form.busy ? 'Adding…' : 'Add Section'}</BusyButton>
    </Form>
  );
}

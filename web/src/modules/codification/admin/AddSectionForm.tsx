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
import { useSubmit } from '../../../core/useSubmit.js';
import BusyButton from '../../../core/BusyButton.jsx';
import { api } from '../../../core/api.js';
import { refresh } from '../../../core/loaded.js';
import FormError from '../../../core/FormError.jsx';
import { useUnsavedChanges } from '../../../core/unsavedChanges.js';
import { flattenTreeSections } from '../codeHelpers.jsx';
import type { ShowToast } from '../../../core/toast.jsx';
import type { CodeChapter } from '../types.js';
import type { CodeSectionAddedOut } from '../../../core/apiTypes/index.js';

/**
 * Kept by the page, whose addresses are under `within`, so what was typed survives a switch of tab. The chosen chapter is passed in
 * because loading the code corrects it.
 */
interface AddSectionOptions {
  within: string;
  newSecChapId: string;
  setNewSecChapId: (id: string) => void;
  showToast: ShowToast;
}

export function useAddSectionForm({ within, newSecChapId, setNewSecChapId, showToast }: AddSectionOptions) {
  const [addSectionError, setAddSectionError] = useState<unknown>(null);
  const [addWarnings, setAddWarnings] = useState<string[]>([]);
  const [newSecParentId, setNewSecParentId] = useState('');
  const [newSecNum, setNewSecNum] = useState('');
  const [newSecTitle, setNewSecTitle] = useState('');
  useUnsavedChanges(Boolean(newSecNum.trim() || newSecTitle.trim()), { within });

  const [adding, handleSubmit] = useSubmit(async () => {
    setAddSectionError(null);
    setAddWarnings([]);
    try {
      const created = await api<CodeSectionAddedOut>('/api/codification/sections', {
        method: 'POST',
        body: JSON.stringify({
          chapter_id: Number(newSecChapId),
          parent_id: newSecParentId ? Number(newSecParentId) : null,
          section_number: newSecNum.trim(),
          title: newSecTitle.trim(),
        }),
      });
      setAddWarnings(created?.warnings || []);
      setNewSecNum(''); setNewSecTitle('');
      showToast('Section added as a draft. Open it to add the text and publish it.', 'ok');
      await refresh('/api/codification');
    } catch (err) {
      setAddSectionError(err);
    }
  });

  return {
    addSectionError,
    addWarnings,
    newSecChapId,
    setNewSecChapId,
    newSecParentId,
    setNewSecParentId,
    newSecNum,
    setNewSecNum,
    newSecTitle,
    setNewSecTitle,
    adding,
    handleSubmit,
  };
}

export type SectionAddForm = ReturnType<typeof useAddSectionForm>;

export default function AddSectionForm({ form, allChapters }: { form: SectionAddForm; allChapters: CodeChapter[] }) {
  const {
    addSectionError,
    addWarnings,
    newSecChapId,
    setNewSecChapId,
    newSecParentId,
    setNewSecParentId,
    newSecNum,
    setNewSecNum,
    newSecTitle,
    setNewSecTitle,
    adding,
    handleSubmit,
  } = form;
  const selectedAddChapter = allChapters.find((c) => String(c.id) === String(newSecChapId));
  const parentCandidates = selectedAddChapter ? flattenTreeSections(selectedAddChapter.sections || [], selectedAddChapter, []) : [];

  return (
    <form
      className="row row-end"
      data-no-unsaved
      onSubmit={handleSubmit}
    >
      <FormError error={addSectionError} />
      {addWarnings.length > 0 && (
        <div role="status" className="box-pad box-warn full-basis">
          <strong>Saved, but check these:</strong> {addWarnings.join(' ')}
        </div>
      )}
      <div className="field min-sm">
        <label htmlFor="codificationadminpage-chapter">Chapter</label>
        <select id="codificationadminpage-chapter" name="chapter_id" value={newSecChapId} onChange={(e) => { setNewSecChapId(e.target.value); setNewSecParentId(''); }}>
          {allChapters.map(c => <option key={c.id} value={c.id}>{c.code_prefix} — {c.title}</option>)}
        </select>
      </div>
      <div className="field min-sm">
        <label htmlFor="codificationadminpage-parent-section-optional">Parent Section (optional)</label>
        <select id="codificationadminpage-parent-section-optional" name="parent_id" value={newSecParentId} onChange={(e) => setNewSecParentId(e.target.value)}>
          <option value="">Top-level section</option>
          {parentCandidates.map((p) => (
            <option key={p.id} value={p.id}>
              {`${'— '.repeat(p.ancestors?.length || 0)}${p.section_number} ${p.title}`}
            </option>
          ))}
        </select>
      </div>
      <Field label="Section #" className="min-xs" required>
        <input id="codificationadminpage-section" placeholder="e.g. 101.010" name="section_number" value={newSecNum} onChange={(e) => setNewSecNum(e.target.value)} />
      </Field>
      <Field label="New Section Title" className="field-main" required>
        <input id="codificationadminpage-new-section-title" placeholder="e.g. Stormwater Runoff" name="title" value={newSecTitle} onChange={(e) => setNewSecTitle(e.target.value)} />
      </Field>
      <BusyButton type="submit" className="btn sm primary" busy={adding}>{adding ? 'Adding…' : 'Add Section'}</BusyButton>
    </form>
  );
}

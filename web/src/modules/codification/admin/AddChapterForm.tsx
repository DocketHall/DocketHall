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
import { useSubmit } from '../../../core/useSubmit.js';
import BusyButton from '../../../core/BusyButton.jsx';
import { api } from '../../../core/api.js';
import FormError from '../../../core/FormError.jsx';
import { useUnsavedChanges } from '../../../core/unsavedChanges.js';
import type { ShowToast } from '../../../core/toast.jsx';
import type { CodeChapter } from '../types.js';

/** Kept by the page, whose addresses are under `within`, so what was typed survives a switch of tab. */
interface AddChapterOptions {
  within: string;
  allChapters: CodeChapter[];
  loadCode: () => Promise<unknown>;
  showToast: ShowToast;
}

export function useAddChapterForm({ within, allChapters, loadCode, showToast }: AddChapterOptions) {
  const [addChapterError, setAddChapterError] = useState<unknown>(null);
  const [newPrefix, setNewPrefix] = useState('');
  const [newChapTitle, setNewChapTitle] = useState('');
  useUnsavedChanges(Boolean(newPrefix.trim() || newChapTitle.trim()), { within });

  const [adding, handleSubmit] = useSubmit(async () => {
    setAddChapterError(null);
    try {
      await api('/api/codification/chapters', {
        method: 'POST',
        body: JSON.stringify({ code_prefix: newPrefix.trim(), title: newChapTitle.trim(), sort_order: allChapters.length + 1 }),
      });
      setNewPrefix(''); setNewChapTitle('');
      showToast('Chapter added', 'ok');
      await loadCode();
    } catch (err) {
      setAddChapterError(err);
    }
  });

  return { addChapterError, newPrefix, setNewPrefix, newChapTitle, setNewChapTitle, adding, handleSubmit };
}

export type ChapterForm = ReturnType<typeof useAddChapterForm>;

export default function AddChapterForm({ form }: { form: ChapterForm }) {
  const { addChapterError, newPrefix, setNewPrefix, newChapTitle, setNewChapTitle, adding, handleSubmit } = form;
  return (
    <form
      className="row row-end"
      data-no-unsaved
      onSubmit={handleSubmit}
    >
      <FormError error={addChapterError} />
      <div className="field min-xs">
        <label htmlFor="codificationadminpage-chapter-prefix">Chapter Prefix (required)</label>
        <input id="codificationadminpage-chapter-prefix" required placeholder="e.g. 10XX" name="code_prefix" value={newPrefix} onChange={(e) => setNewPrefix(e.target.value)} />
      </div>
      <div className="field field-main">
        <label htmlFor="codificationadminpage-new-chapter-title">New Chapter Title (required)</label>
        <input id="codificationadminpage-new-chapter-title" required placeholder="e.g. Environmental Regulations" name="title" value={newChapTitle} onChange={(e) => setNewChapTitle(e.target.value)} />
      </div>
      <BusyButton type="submit" className="btn sm primary" busy={adding}>{adding ? 'Adding…' : 'Add Chapter'}</BusyButton>
    </form>
  );
}

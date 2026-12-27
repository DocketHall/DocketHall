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
import { api } from '../../../core/api.js';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import ModalDialog from '../../../core/ModalDialog.jsx';
import ModalHeader from '../../../core/ModalHeader.jsx';
import { guardNavigation, useUnsavedChanges } from '../../../core/unsavedChanges.js';
import type { FormEvent } from 'react';
import type { ShowToast } from '../../../core/toast.jsx';
import type { EditingChapter } from '../types.js';

export function useEditChapter({ loadCode, showToast }: { loadCode: () => Promise<unknown>; showToast: ShowToast }) {
  const [chapterError, setChapterError] = useState<unknown>(null);
  const [editingChapter, setEditingChapter] = useState<EditingChapter | null>(null);
  const [savingChapter, setSavingChapter] = useState(false);
  const [saved, setSaved] = useState<EditingChapter | null>(null);
  // openChapter sets `saved` along with the chapter being edited.
  useUnsavedChanges(Boolean(editingChapter)
    && (editingChapter!.code_prefix !== saved!.code_prefix || editingChapter!.title !== saved!.title));

  const openChapter = (chapter: EditingChapter) => {
    setChapterError(null);
    setSaved(chapter);
    setEditingChapter(chapter);
  };
  const close = () => { if (!savingChapter) guardNavigation(() => setEditingChapter(null), { to: '/app/codification-admin' }); };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setChapterError(null);
    setSavingChapter(true);
    try {
      // The form that submits is drawn only while a chapter is being edited.
      await api(`/api/codification/chapters/${editingChapter!.id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          code_prefix: editingChapter!.code_prefix.trim(),
          title: editingChapter!.title.trim(),
        }),
        opened: { code_prefix: saved!.code_prefix, title: saved!.title },
      });
      showToast('Chapter updated', 'ok');
      setEditingChapter(null);
      await loadCode();
    } catch (err) {
      setChapterError(err);
    } finally {
      setSavingChapter(false);
    }
  };

  return { openChapter, close, chapterError, editingChapter, setEditingChapter, savingChapter, handleSubmit };
}

export default function EditChapterDialog({ edit }: { edit: ReturnType<typeof useEditChapter> }) {
  const { close, chapterError, editingChapter, setEditingChapter, savingChapter, handleSubmit } = edit;
  if (!editingChapter) return null;
  return (
    <ModalDialog
      ariaLabelledBy="edit-chapter-title"
      onClose={close}
      className="modal-backdrop"
    >
      <div className="modal-card sm">
        <ModalHeader id="edit-chapter-title" onClose={close}>Edit Code Chapter</ModalHeader>
        <form
          onSubmit={handleSubmit}
          className="stack"
        >
          <FormError error={chapterError} fields={{ code_prefix: 'chap-edit-prefix', title: 'chap-edit-title' }} />
          <div className="field">
            <label htmlFor="chap-edit-prefix">Chapter Prefix (required)</label>
            <input id="chap-edit-prefix" required value={editingChapter.code_prefix} onChange={(e) => { const { value } = e.target; setEditingChapter((f) => ({ ...f!, code_prefix: value })); }} />
          </div>
          <div className="field">
            <label htmlFor="chap-edit-title">Chapter Title (required)</label>
            <input id="chap-edit-title" required value={editingChapter.title} onChange={(e) => { const { value } = e.target; setEditingChapter((f) => ({ ...f!, title: value })); }} />
          </div>
          <div className="actions actions-end">
            <BusyButton type="button" className="btn" busy={savingChapter} onClick={close}>Cancel</BusyButton>
            <BusyButton type="submit" className="btn primary" busy={savingChapter}>{savingChapter ? 'Saving…' : 'Save Chapter'}</BusyButton>
          </div>
        </form>
      </div>
    </ModalDialog>
  );
}

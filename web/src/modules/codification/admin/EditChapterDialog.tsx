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
import { api } from '../../../core/api.js';
import { refresh } from '../../../core/loaded.js';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import ModalDialog from '../../../core/ModalDialog.jsx';
import CloseDialogButton from '../../../core/CloseDialogButton.jsx';
import ModalHeader from '../../../core/ModalHeader.jsx';
import type { FormEvent } from 'react';
import type { ShowToast } from '../../../core/toast.jsx';
import type { EditingChapter } from '../types.js';

export const chapterToEdit = (c: EditingChapter): EditingChapter => ({
  id: c.id, code_prefix: c.code_prefix || '', title: c.title || '',
});

export function useEditChapter({ showToast }: { showToast: ShowToast }) {
  const [chapterError, setChapterError] = useState<unknown>(null);
  const [editingChapter, setEditingChapter] = useState<EditingChapter | null>(null);
  const [savingChapter, setSavingChapter] = useState(false);
  const [saved, setSaved] = useState<EditingChapter | null>(null);

  const openChapter = (chapter: EditingChapter) => {
    setChapterError(null);
    setSaved(chapter);
    setEditingChapter(chapter);
  };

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
        // openChapter sets `saved` along with the chapter being edited.
        opened: { code_prefix: saved!.code_prefix, title: saved!.title },
      });
      showToast('Chapter updated', 'ok');
      setEditingChapter(null);
      await refresh('/api/codification');
    } catch (err) {
      setChapterError(err);
    } finally {
      setSavingChapter(false);
    }
  };

  return { openChapter, chapterError, editingChapter, setEditingChapter, savingChapter, handleSubmit };
}

export default function EditChapterDialog({ edit }: { edit: ReturnType<typeof useEditChapter> }) {
  const { chapterError, editingChapter, setEditingChapter, savingChapter, handleSubmit } = edit;
  if (!editingChapter) return null;
  return (
    <ModalDialog
      ariaLabelledBy="edit-chapter-title"
      onClose={() => setEditingChapter(null)}
      busy={savingChapter}
      className="modal-backdrop"
    >
      <div className="modal-card sm">
        <ModalHeader id="edit-chapter-title">Edit Code Chapter</ModalHeader>
        <form
          onSubmit={handleSubmit}
          className="stack"
        >
          <FormError error={chapterError} fields={{ code_prefix: 'chap-edit-prefix', title: 'chap-edit-title' }} />
          <Field label="Chapter Prefix" required>
            <input id="chap-edit-prefix" value={editingChapter.code_prefix} onChange={(e) => { const { value } = e.target; setEditingChapter((f) => ({ ...f!, code_prefix: value })); }} />
          </Field>
          <Field label="Chapter Title" required>
            <input id="chap-edit-title" value={editingChapter.title} onChange={(e) => { const { value } = e.target; setEditingChapter((f) => ({ ...f!, title: value })); }} />
          </Field>
          <div className="actions actions-end">
            <CloseDialogButton />
            <BusyButton type="submit" className="btn primary" busy={savingChapter}>{savingChapter ? 'Saving…' : 'Save Chapter'}</BusyButton>
          </div>
        </form>
      </div>
    </ModalDialog>
  );
}

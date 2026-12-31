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
import { api } from '../../../core/api.js';
import { useAppForm } from '../../../core/form.js';
import { refresh } from '../../../core/loaded.js';
import BusyButton from '../../../core/BusyButton.jsx';
import Form from '../../../core/Form.jsx';
import ModalDialog from '../../../core/ModalDialog.jsx';
import CloseDialogButton from '../../../core/CloseDialogButton.jsx';
import ModalHeader from '../../../core/ModalHeader.jsx';
import type { ShowToast } from '../../../core/toast.jsx';
import type { EditingChapter } from '../types.js';
import type { SavedChapterOut } from '../../../core/apiTypes/index.js';

export const chapterToEdit = (c: EditingChapter): EditingChapter => ({
  id: c.id, code_prefix: c.code_prefix || '', title: c.title || '',
});

export default function EditChapterDialog({ chapter, onClose, showToast }: { chapter: EditingChapter; onClose: () => void; showToast: ShowToast }) {
  const form = useAppForm({
    values: { code_prefix: chapter.code_prefix, title: chapter.title },
    record: chapter.id,
    send: ({ code_prefix, title }, { opened }) => api<SavedChapterOut>(`/api/codification/chapters/${chapter.id}`, {
      method: 'PATCH',
      body: JSON.stringify({ code_prefix: code_prefix.trim(), title: title.trim() }),
      opened,
    }),
    done: async () => {
      showToast('Chapter updated', 'ok');
      onClose();
      await refresh('/api/codification');
    },
  });
  return (
    <ModalDialog
      ariaLabelledBy="edit-chapter-title"
      onClose={onClose}
      busy={form.busy}
      className="modal-backdrop"
    >
      <div className="modal-card sm">
        <ModalHeader id="edit-chapter-title">Edit Code Chapter</ModalHeader>
        <Form of={form} className="stack">
          <Field label="Chapter Prefix" required>
            <input id="chap-edit-prefix" {...form.register('code_prefix')} />
          </Field>
          <Field label="Chapter Title" required>
            <input id="chap-edit-title" {...form.register('title')} />
          </Field>
          <div className="actions actions-end">
            <CloseDialogButton />
            <BusyButton type="submit" className="btn primary" busy={form.busy}>{form.busy ? 'Saving…' : 'Save Chapter'}</BusyButton>
          </div>
        </Form>
      </div>
    </ModalDialog>
  );
}

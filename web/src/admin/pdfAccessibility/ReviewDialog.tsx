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
import { api } from '../../core/api.js';
import BusyButton from '../../core/BusyButton.jsx';
import Field from '../../core/Field.jsx';
import Form from '../../core/Form.jsx';
import ModalDialog from '../../core/ModalDialog.jsx';
import ModalHeader from '../../core/ModalHeader.jsx';
import CloseDialogButton from '../../core/CloseDialogButton.jsx';
import PersonChecks from '../../core/PersonChecks.jsx';
import { useAppForm } from '../../core/form.js';
import { refresh } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import type { AuditItem } from './types.js';

/** Record that a person checked a file, and how. */
export default function ReviewDialog({ item, onClose }: { item: AuditItem; onClose: () => void }) {
  const showToast = useToast();
  const form = useAppForm({
    values: { note: '' },
    send: async ({ note }) => {
      await api(`/api/pdf/reviews/${item.source_type}/${item.source_id}`, { method: 'POST', body: JSON.stringify({ note: note.trim() }) });
    },
    done: async () => {
      onClose();
      showToast(`Recorded your review of "${item.title}"`, 'ok');
      await refresh('/api/pdf/audit');
    },
  });
  return (
    <ModalDialog className="modal-backdrop" ariaLabelledBy="pdf-review-title" onClose={onClose} busy={form.busy}>
      <div className="modal-card sm">
        <ModalHeader id="pdf-review-title">Mark Reviewed</ModalHeader>
        <p className="gap-below flush-top">{item.title}</p>
        <PersonChecks />
        <Form of={form} noValidate>
          <Field label="What you checked and how" hint="For example: read it with a screen reader, and compared the headings and tables." required>
            <textarea rows={3} maxLength={500} {...form.register('note')} />
          </Field>
          <div className="modal-footer">
            <CloseDialogButton />
            <BusyButton type="submit" className="btn primary" busy={form.busy}>{form.busy ? 'Saving…' : 'Record Review'}</BusyButton>
          </div>
        </Form>
      </div>
    </ModalDialog>
  );
}

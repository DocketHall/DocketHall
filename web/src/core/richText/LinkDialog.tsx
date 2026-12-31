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
import Field from '../Field.jsx';
import Form from '../Form.jsx';
import { useAppForm } from '../form.js';
import BusyButton from '../BusyButton.jsx';
import type { ApplyEdit } from '../componentTypes.js';
import ModalDialog from '../ModalDialog.jsx';
import CloseDialogButton from '../CloseDialogButton.jsx';

/** Mounted only while open, so it starts fresh each time. */
interface LinkDialogProps {
  fieldId: string;
  initialText: string;
  applyEdit: ApplyEdit;
  onClose: () => void;
}

export default function LinkDialog({ fieldId, initialText, applyEdit, onClose }: LinkDialogProps) {
  const form = useAppForm({
    values: { url: 'https://', text: initialText },
    send: async ({ url, text }) => {
      const link = { url: url.trim(), text: text.trim() };
      if (!link.url || link.url === 'https://') throw new Error('Please enter a valid link URL.');
      if (!link.text) throw new Error('Enter link text that says where the link goes.');
      return link;
    },
    done: (link) => {
      onClose();
      applyEdit((src, start, end) => ({
        text: `${src.slice(0, start)}[${link.text}](${link.url})${src.slice(end)}`,
        selStart: start + 1,
        selEnd: start + 1 + link.text.length,
      }));
    },
  });

  return (
    <ModalDialog className="modal-backdrop" ariaLabel="Insert Link" onClose={onClose}>
      <div className="modal-card sm">
        <div className="between gap-below">
          <h2 className="card-title">Insert Link</h2>
          <CloseDialogButton className="btn sm">Close</CloseDialogButton>
        </div>
        <Form of={form}>
          <Field label="Link URL (https://..., /#..., or mailto:...)" className="gap-below" required>
            <input id={`${fieldId}-link-url`}
              type="text"
              {...form.register('url')} />
          </Field>
          <div className="field gap-below">
            <label htmlFor={`${fieldId}-link-text`}>Descriptive Link Text</label>
            <input
              id={`${fieldId}-link-text`}
              type="text"
              placeholder="e.g. Download 2026 Budget (PDF)"
              {...form.register('text')}
            />
          </div>
          <div className="actions actions-end gap-above-sm">
            <CloseDialogButton />
            <BusyButton type="submit" className="btn primary" busy={form.busy}>Insert Link</BusyButton>
          </div>
        </Form>
      </div>
    </ModalDialog>
  );
}

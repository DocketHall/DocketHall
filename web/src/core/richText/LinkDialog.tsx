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
import BusyButton from '../BusyButton.jsx';
import type { FormEvent } from 'react';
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
  const [linkUrl, setLinkUrl] = useState('https://');
  const [linkText, setLinkText] = useState(initialText);
  const [linkErr, setLinkErr] = useState('');

  const handleInsertLinkSubmit = (e: FormEvent) => {
    e.preventDefault();
    const cleanUrl = linkUrl.trim();
    if (!cleanUrl || cleanUrl === 'https://') {
      setLinkErr('Please enter a valid link URL.');
      return;
    }
    const labelText = linkText.trim();
    if (!labelText) {
      setLinkErr('Enter link text that says where the link goes.');
      return;
    }
    onClose();
    applyEdit((src, start, end) => {
      const snippet = `[${labelText}](${cleanUrl})`;
      const next = `${src.slice(0, start)}${snippet}${src.slice(end)}`;
      return {
        text: next,
        selStart: start + 1,
        selEnd: start + 1 + labelText.length,
      };
    });
  };

  return (
    <ModalDialog className="modal-backdrop" ariaLabel="Insert Link" onClose={onClose}>
      <div className="modal-card sm">
        <div className="between gap-below">
          <h2 className="card-title">Insert Link</h2>
          <CloseDialogButton className="btn sm">Close</CloseDialogButton>
        </div>
        <form onSubmit={handleInsertLinkSubmit}>
          <div className="field gap-below">
            <label htmlFor={`${fieldId}-link-url`}>Link URL (https://..., /#..., or mailto:...) *</label>
            <input aria-required="true"
              id={`${fieldId}-link-url`}
              type="text"
              value={linkUrl}
              onChange={(e) => { setLinkUrl(e.target.value); setLinkErr(''); }}
              required
            />
          </div>
          <div className="field gap-below">
            <label htmlFor={`${fieldId}-link-text`}>Descriptive Link Text</label>
            <input
              id={`${fieldId}-link-text`}
              type="text"
              placeholder="e.g. Download 2026 Budget (PDF)"
              value={linkText}
              onChange={(e) => setLinkText(e.target.value)}
            />
          </div>
          {linkErr && <div role="alert" className="error-msg gap-below-sm">{linkErr}</div>}
          <div className="actions actions-end gap-above-sm">
            <CloseDialogButton />
            <BusyButton type="submit" className="btn primary" busy={false}>Insert Link</BusyButton>
          </div>
        </form>
      </div>
    </ModalDialog>
  );
}

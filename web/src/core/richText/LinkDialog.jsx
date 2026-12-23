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
import ModalDialog from '../ModalDialog.jsx';

/** Mounted only while open, so it starts fresh each time. */
export default function LinkDialog({ fieldId, initialText, applyEdit, onClose }) {
  const [linkUrl, setLinkUrl] = useState('https://');
  const [linkText, setLinkText] = useState(initialText);
  const [linkErr, setLinkErr] = useState('');

  const handleInsertLinkSubmit = (e) => {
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
    <ModalDialog className="modal-backdrop" ariaLabel="Insert Link" onClose={() => onClose()}>
      <div className="modal-card" style={{ maxWidth: 460, width: '94vw' }}>
        <div className="between" style={{ marginBottom: '.65rem' }}>
          <h2 style={{ margin: 0, fontSize: '1.17rem' }}>Insert Link</h2>
          <button type="button" className="btn sm" onClick={() => onClose()}>Close</button>
        </div>
        <form onSubmit={handleInsertLinkSubmit}>
          <div className="field" style={{ marginBottom: '.65rem' }}>
            <label htmlFor={`${fieldId}-link-url`}>Link URL (https://..., /#..., or mailto:...) *</label>
            <input aria-required="true"
              id={`${fieldId}-link-url`}
              type="text"
              value={linkUrl}
              onChange={(e) => { setLinkUrl(e.target.value); setLinkErr(''); }}
              required
            />
          </div>
          <div className="field" style={{ marginBottom: '.65rem' }}>
            <label htmlFor={`${fieldId}-link-text`}>Descriptive Link Text</label>
            <input
              id={`${fieldId}-link-text`}
              type="text"
              placeholder="e.g. Download 2026 Budget (PDF)"
              value={linkText}
              onChange={(e) => setLinkText(e.target.value)}
            />
          </div>
          {linkErr && <div role="alert" className="error-msg" style={{ marginBottom: '.5rem' }}>{linkErr}</div>}
          <div className="actions" style={{ justifyContent: 'flex-end' }}>
            <button type="button" className="btn" onClick={() => onClose()}>Cancel</button>
            <button type="submit" className="btn primary">Insert Link</button>
          </div>
        </form>
      </div>
    </ModalDialog>
  );
}

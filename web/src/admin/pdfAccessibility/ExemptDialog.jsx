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
import ModalDialog from '../../core/ModalDialog.jsx';
import RequiredMark from '../../core/RequiredMark.jsx';
import { EXEMPTION_CONDITIONS } from './constants.js';

function ExemptFields({ exemption, setExemption }) {
  return (
    <>
      <div className="field">
        <label htmlFor="pdf-exempt-type">Which exemption applies</label>
        <select
          id="pdf-exempt-type"
          value={exemption.exemption_type}
          onChange={(e) => { const { value } = e.target; setExemption((x) => ({ ...x, exemption_type: value, conditions: {} })); }}
        >
          <option value="archived_web">Archived web content</option>
          <option value="preexisting_document">Preexisting document, not in current use</option>
        </select>
      </div>
      <div className="field">
        <label htmlFor="pdf-exempt-date">Date the document was created<RequiredMark /></label>
        <input
          id="pdf-exempt-date"
          type="date"
          required
          value={exemption.document_date}
          onChange={(e) => { const { value } = e.target; setExemption((x) => ({ ...x, document_date: value })); }}
        />
      </div>
      <fieldset style={{ marginBottom: '.6rem', fontSize: '.86rem' }}>
        <legend>Confirm each condition</legend>
        {EXEMPTION_CONDITIONS[exemption.exemption_type].map(([key, label]) => (
          <label key={key} style={{ display: 'flex', gap: '.45rem', alignItems: 'start' }}>
            <input
              type="checkbox"
              checked={Boolean(exemption.conditions[key])}
              onChange={(e) => { const { checked } = e.target; setExemption((x) => ({ ...x, conditions: { ...x.conditions, [key]: checked } })); }}
            />
            {label}
          </label>
        ))}
      </fieldset>
    </>
  );
}

export default function ExemptDialog({ exemptModal, setExemptModal, exemptReason, setExemptReason, exemption, setExemption, updateTriage }) {
  const complete = exemptReason.trim().length >= 8 && Boolean(exemption.document_date)
    && EXEMPTION_CONDITIONS[exemption.exemption_type].every(([key]) => exemption.conditions[key]);
  return (
    <ModalDialog
      className="modal-backdrop"
      ariaLabelledBy="pdf-exempt-title"
      onClose={() => setExemptModal(null)}
    >
      <div className="modal-card sm" style={{ maxWidth: 'min(460px, calc(100vw - 1.5rem))' }}>
        <div className="modal-header">
          <h2 id="pdf-exempt-title">Mark as Exempt (Not Accessible)</h2>
          <button type="button" className="btn sm" aria-label="Close dialog" onClick={() => setExemptModal(null)}><span aria-hidden="true">✕</span></button>
        </div>
        <p className="muted" style={{ fontSize: '.86rem' }}>
          An exemption is a legal exception, not accessibility. The city must still provide the information when asked. If this PDF is replaced or edited, the exemption is removed.
        </p>
        <ExemptFields exemption={exemption} setExemption={setExemption} />
        <label htmlFor="pdf-exempt-reason" className="muted" style={{ fontSize: '.82rem', display: 'block', marginBottom: '.25rem' }}>
          Justification / attorney note (required, min 8 chars)
        </label>
        <textarea
          id="pdf-exempt-reason"
          rows={3}
          value={exemptReason}
          onChange={(e) => setExemptReason(e.target.value)}
          placeholder="e.g., Pre-compliance historical report kept unmodified for archival reference."
          style={{ width: '100%' }}
        />
        <div className="modal-footer">
          <button type="button" className="btn" onClick={() => setExemptModal(null)}>Cancel</button>
          <button
            type="button"
            className="btn primary"
            disabled={!complete}
                onClick={() => updateTriage(exemptModal, 'archived_exempt', exemptReason.trim())}
              >
                Save Exempt Status
              </button>
            </div>
          </div>
        </ModalDialog>
  );
}

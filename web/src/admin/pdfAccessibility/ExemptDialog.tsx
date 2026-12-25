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
import BusyButton from '../../core/BusyButton.jsx';
import Field from '../../core/Field.jsx';
import FormError from '../../core/FormError.jsx';
import ModalDialog from '../../core/ModalDialog.jsx';
import { formatDateOnly } from '../../core/format.js';
import { EXEMPTION_CONDITIONS } from './constants.js';
import type { AuditItem, ExemptionType } from './types.js';
import type { AuditView } from './useAuditActions.js';

function Conditions({ exemption, setExemption }: Pick<AuditView, 'exemption' | 'setExemption'>) {
  return (
    <fieldset className="gap-below small-text">
      <legend>Confirm each condition</legend>
      {EXEMPTION_CONDITIONS[exemption.exemption_type].map(([key, label]) => (
        <label key={key} className="check-option align-top">
          <input
            type="checkbox"
            name={key}
            checked={Boolean(exemption.conditions[key])}
            onChange={(e) => { const { checked } = e.target; setExemption((x) => ({ ...x, conditions: { ...x.conditions, [key]: checked } })); }}
          />
          {label}
        </label>
      ))}
    </fieldset>
  );
}

export default function ExemptDialog({
  exemptModal, setExemptModal, exemptError, exemptReason, setExemptReason, exemption, setExemption, saveExemption, triageBusyKey, complianceDate,
}: AuditView) {
  const close = () => setExemptModal(null);
  const archived = exemption.exemption_type === 'archived_web';
  const limit = complianceDate ? `Must be before the compliance date, ${formatDateOnly(complianceDate)}.` : '';
  const dateHint = limit && `${limit} ${archived
    ? 'For a scan, use the date of the paper, not of the scan.'
    : 'The file must also have been posted here before then, and not replaced on or after it.'}`;
  return (
    <ModalDialog className="modal-backdrop" ariaLabelledBy="pdf-exempt-title" onClose={close}>
      <div className="modal-card sm">
        <div className="modal-header">
          <h2 id="pdf-exempt-title">Mark as Exempt (Not Accessible)</h2>
          <button type="button" className="btn sm" aria-label="Close dialog" onClick={close}><span aria-hidden="true">✕</span></button>
        </div>
        <p className="gap-below-sm flush-top">{(exemptModal as AuditItem /* shown only for a chosen file */).title}</p>
        <p className="muted small-text">
          An exemption is a legal exception, not accessibility. The city must still provide the information when asked. If this PDF is replaced or edited, the exemption is removed.
        </p>
        <form noValidate onSubmit={saveExemption}>
          <FormError error={exemptError} />
          <Field label="Which exemption applies">
            <select
              name="exemption_type"
              value={exemption.exemption_type}
              onChange={(e) => { const { value } = e.target; setExemption((x) => ({ ...x, exemption_type: value as ExemptionType /* the options below */, conditions: {} })); }}
            >
              <option value="archived_web">Archived web content</option>
              <option value="preexisting_document">Preexisting document, not in current use</option>
            </select>
          </Field>
          <Field label={archived ? 'Date of the document (for a scan, of the original paper)' : 'Date the document was created'} hint={dateHint} required>
            <input
              name="document_date"
              type="date"
              value={exemption.document_date}
              onChange={(e) => { const { value } = e.target; setExemption((x) => ({ ...x, document_date: value })); }}
            />
          </Field>
          <p className="muted small-text">
            {archived
              ? 'The public finds this file only in the document archive. Other pages link to it there.'
              : 'The file stays where it is. The document archive also lists it as an older document.'}
          </p>
          <Conditions exemption={exemption} setExemption={setExemption} />
          <Field label="Reason or attorney note" hint="At least 8 characters. For example: historical report kept unchanged for reference." required>
            <textarea name="exempt_reason" rows={3} value={exemptReason} onChange={(e) => setExemptReason(e.target.value)} />
          </Field>
          <div className="modal-footer">
            <button type="button" className="btn" onClick={close}>Cancel</button>
            <BusyButton type="submit" className="btn primary" busy={triageBusyKey}>{triageBusyKey ? 'Saving…' : 'Save Exempt Status'}</BusyButton>
          </div>
        </form>
      </div>
    </ModalDialog>
  );
}

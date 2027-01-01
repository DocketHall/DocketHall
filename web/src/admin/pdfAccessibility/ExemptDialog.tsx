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
import { useWatch } from 'react-hook-form';
import BusyButton from '../../core/BusyButton.jsx';
import Field from '../../core/Field.jsx';
import Form from '../../core/Form.jsx';
import ModalDialog from '../../core/ModalDialog.jsx';
import CloseDialogButton from '../../core/CloseDialogButton.jsx';
import ModalHeader from '../../core/ModalHeader.jsx';
import { useAppForm } from '../../core/form.js';
import { formatDateOnly } from '../../core/format.js';
import { refresh } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import { EMPTY_EXEMPTION, EXEMPTION_CONDITIONS } from './constants.js';
import { putTriage, sayTriaged } from './triage.js';
import type { AuditItem, ExemptionType } from './types.js';

/** The boxes are named as the API names the conditions, so that the one it refuses is marked. */
function Conditions({ type, confirmed, onChange }: { type: ExemptionType; confirmed: Record<string, boolean>; onChange: (next: Record<string, boolean>) => void }) {
  return (
    <fieldset className="gap-below small-text">
      <legend>Confirm each condition</legend>
      {EXEMPTION_CONDITIONS[type].map(([key, label]) => (
        <label key={key} className="check-option align-top">
          <input type="checkbox" name={key} checked={Boolean(confirmed[key])} onChange={(e) => onChange({ ...confirmed, [key]: e.target.checked })} />
          {label}
        </label>
      ))}
    </fieldset>
  );
}

export default function ExemptDialog({ item, complianceDate, onClose }: { item: AuditItem; complianceDate: string; onClose: () => void }) {
  const showToast = useToast();
  const form = useAppForm({
    values: { ...EMPTY_EXEMPTION, exempt_reason: item.exempt_reason || '' },
    send: ({ exempt_reason, ...exemption }) => putTriage(item, { triage_status: 'archived_exempt', exempt_reason: exempt_reason.trim(), ...exemption }),
    done: async () => {
      sayTriaged(showToast, item, 'archived_exempt');
      onClose();
      await refresh('/api/pdf/audit');
    },
  });
  const type = useWatch({ control: form.control, name: 'exemption_type' });
  const conditions = useWatch({ control: form.control, name: 'conditions' });
  const archived = type === 'archived_web';
  const limit = complianceDate ? `Must be before the compliance date, ${formatDateOnly(complianceDate)}.` : '';
  const dateHint = limit && `${limit} ${archived
    ? 'For a scan, use the date of the paper, not of the scan.'
    : 'The file must also have been posted here before then, and not replaced on or after it.'}`;
  return (
    <ModalDialog className="modal-backdrop" ariaLabelledBy="pdf-exempt-title" onClose={onClose} busy={form.busy}>
      <div className="modal-card sm">
        <ModalHeader id="pdf-exempt-title">Mark as Exempt (Not Accessible)</ModalHeader>
        <p className="gap-below-sm flush-top">{item.title}</p>
        <p className="muted small-text">
          An exemption is a legal exception, not accessibility. The city must still provide the information when asked. If this PDF is replaced or edited, the exemption is removed.
        </p>
        <Form of={form} noValidate>
          <Field label="Which exemption applies">
            <select {...form.register('exemption_type', { onChange: () => form.set('conditions', {}) })}>
              <option value="archived_web">Archived web content</option>
              <option value="preexisting_document">Preexisting document, not in current use</option>
            </select>
          </Field>
          <Field label={archived ? 'Date of the document (for a scan, of the original paper)' : 'Date the document was created'} hint={dateHint} required>
            <input type="date" {...form.register('document_date')} />
          </Field>
          <p className="muted small-text">
            {archived
              ? 'The public finds this file only in the document archive. Other pages link to it there.'
              : 'The file stays where it is. The document archive also lists it as an older document.'}
          </p>
          <Conditions type={type} confirmed={conditions} onChange={(next) => form.set('conditions', next)} />
          <Field label="Reason or attorney note" hint="At least 8 characters. For example: historical report kept unchanged for reference." required>
            <textarea rows={3} {...form.register('exempt_reason')} />
          </Field>
          <div className="modal-footer">
            <CloseDialogButton />
            <BusyButton type="submit" className="btn primary" busy={form.busy}>{form.busy ? 'Saving…' : 'Save Exempt Status'}</BusyButton>
          </div>
        </Form>
      </div>
    </ModalDialog>
  );
}

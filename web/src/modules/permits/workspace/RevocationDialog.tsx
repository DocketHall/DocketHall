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

import { withTold } from '../../../core/mailStatus.js';
import React, { useId, useState } from 'react';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import ModalDialog from '../../../core/ModalDialog.jsx';
import ModalHeader from '../../../core/ModalHeader.jsx';
import { api } from '../../../core/api.js';
import { formatStatusLabel } from '../../../core/StatusBadge.jsx';
import type { PermitDetail, ShowToast } from '../detailTypes.js';

export type RevocationAction = 'revoke' | 'reinstate';

const WORDS = {
  revoke: {
    title: 'Revoke permit',
    label: 'Reason for Revocation (required)',
    hint: 'The applicant is emailed this and can read it on the permit. It is not public.',
    button: 'Revoke Permit',
    done: 'Revoked',
    missing: 'Enter a reason for revoking the permit.',
  },
  reinstate: {
    title: 'Reinstate permit',
    label: 'Reason for Reinstatement (required)',
    hint: 'Only staff see this.',
    button: 'Reinstate Permit',
    done: 'Reinstated',
    missing: 'Enter a reason for reinstating the permit.',
  },
};

/** What happens if the person goes on. */
function consequences(action: RevocationAction, permit: PermitDetail) {
  if (action === 'revoke') {
    return 'The permit stops being valid. Scheduled inspections are cancelled, and an open bill to renew it is waived. '
      + 'A renewal still waiting for a decision is denied; one already approved or issued stays. '
      + 'Money already received stays recorded and can be refunded.';
  }
  return `The permit goes back to ${formatStatusLabel(permit.revoked_from_status)}. Bills that the revocation waived are opened again. `
    + 'Cancelled inspections stay cancelled, so schedule them again. The applicant is emailed that the revocation is withdrawn.';
}

/** The confirm step of revoking a permit or reinstating it, with the reason both need. */
export default function RevocationDialog({ action, permit, onClose, onUpdated, showToast }: {
  action: RevocationAction; permit: PermitDetail; onClose: () => void; onUpdated: (permit: PermitDetail) => void; showToast: ShowToast;
}) {
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const id = useId();
  const words = WORDS[action];

  async function save() {
    setError(null);
    if (!reason.trim()) {
      setError({ message: words.missing, detail: [{ loc: ['body', 'reason'], msg: words.missing }] });
      return;
    }
    setBusy(true);
    try {
      const updated = await api<PermitDetail>(`/api/permits/${permit.id}/${action}`, {
        method: 'POST', body: JSON.stringify({ reason: reason.trim() }),
      });
      showToast(withTold(`${words.done} ${permit.permit_number}`, updated), 'ok');
      onUpdated(updated);
      onClose();
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  }

  return (
    <ModalDialog onClose={onClose} ariaLabelledBy={`${id}-title`} className="modal-backdrop top">
      <div className="modal-card sm">
        <ModalHeader id={`${id}-title`} onClose={onClose}>{words.title} {permit.permit_number}?</ModalHeader>
        <p id={`${id}-what`} className="gap-below flush-top">{consequences(action, permit)}</p>
        <form onSubmit={(e) => { e.preventDefault(); save(); }}>
          <FormError error={error} />
          <div className="field gap-below">
            <label htmlFor={`${id}-reason`}>{words.label}</label>
            {/* VoiceOver never reads a dialog's own description, so the field that gets the focus carries it. */}
            <textarea
              id={`${id}-reason`}
              name="reason"
              rows={3}
              maxLength={2000}
              aria-required="true"
              aria-describedby={`${id}-what ${id}-hint`}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
            />
            <span id={`${id}-hint`} className="muted fine-print">{words.hint}</span>
          </div>
          <div className="modal-footer">
            <button type="button" className="btn" onClick={onClose}>Cancel</button>
            <BusyButton type="submit" className={`btn ${action === 'revoke' ? 'danger' : 'primary'}`} busy={busy}>{words.button}</BusyButton>
          </div>
        </form>
      </div>
    </ModalDialog>
  );
}

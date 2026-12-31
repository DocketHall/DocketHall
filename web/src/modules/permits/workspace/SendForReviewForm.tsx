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

import { useWatch } from 'react-hook-form';
import { withTold } from '../../../core/mailStatus.js';
import RequiredMark from '../../../core/RequiredMark.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import Form from '../../../core/Form.jsx';
import { api } from '../../../core/api.js';
import { NOT_SENT, useAppForm } from '../../../core/form.js';
import { useToast } from '../../../core/toast.jsx';
import type { PermitDetail, StaffUser } from '../detailTypes.js';
import type { PermitDetailOut } from '../../../core/apiTypes/index.js';

const BLANK: { user_ids: number[]; message: string } = { user_ids: [], message: '' };

function StaffChoices({ staffUsers, chosen, onChange }: { staffUsers: StaffUser[]; chosen: number[]; onChange: (ids: number[]) => void }) {
  if (staffUsers.length === 0) {
    return <div className="muted fine-print">No active staff can manage permits. Give somebody the permission under Users.</div>;
  }
  return (
    <div role="group" aria-labelledby="send-review-staff" className="check-list">
      {staffUsers.map((u) => {
        const checked = chosen.includes(u.id);
        const lbl = u.title ? `${u.title} (${u.username})` : `${u.username} (${u.role})`;
        return (
          <label key={u.id} className="check-label">
            <input
              type="checkbox"
              checked={checked}
              onChange={() => onChange(checked ? chosen.filter((id) => id !== u.id) : [...chosen, u.id])}
            />
            <span>{lbl}</span>
          </label>
        );
      })}
    </div>
  );
}

/** Stays in place while it is closed, so that Close keeps what was typed. Cancel drops it. */
export default function SendForReviewForm({ permit, within, staffUsers, open, onClose, onUpdated }: {
  permit: PermitDetail; within: string; staffUsers: StaffUser[]; open: boolean; onClose: () => void; onUpdated: (permit: PermitDetail) => void;
}) {
  const showToast = useToast();
  const form = useAppForm({
    values: BLANK,
    record: permit.id,
    blankAfter: true,
    within,
    send: async ({ user_ids, message }) => (user_ids.length ? api<PermitDetailOut>(`/api/permits/${permit.id}/send-for-review`, {
      method: 'POST',
      body: JSON.stringify({ user_ids, message: message.trim() }),
    }) : NOT_SENT),
    done: (updated) => {
      onClose();
      onUpdated(updated);
      showToast(withTold('Permit sent for review', updated), 'ok');
    },
  });
  const chosen = useWatch({ control: form.control, name: 'user_ids' });
  if (!open) return null;
  return (
    <Form of={form} className="box-info box-pad gap-below">
      <div className="between gap-below-sm">
        <strong>Send Permit for Staff Review</strong>
        <button type="button" className="btn sm" onClick={() => { form.startOver(); onClose(); }}>Cancel</button>
      </div>
      <div className="field form-block">
        <span id="send-review-staff" className="field-label">Staff Members<RequiredMark spoken /></span>
        <StaffChoices staffUsers={staffUsers} chosen={chosen} onChange={(ids) => form.set('user_ids', ids)} />
      </div>
      <div className="row inline-entry">
        <div className="field field-wide">
          <label htmlFor="send-review-msg">Optional Message (logged &amp; emailed with permit link)</label>
          <input id="send-review-msg" placeholder="e.g. Please review driveway setback on site plan" {...form.register('message')} />
        </div>
        <BusyButton type="submit" className="btn sm primary" busy={form.busy || !chosen.length}>
          {form.busy ? 'Sending…' : `Send & Notify${chosen.length > 1 ? ` (${chosen.length})` : ''}`}
        </BusyButton>
      </div>
    </Form>
  );
}

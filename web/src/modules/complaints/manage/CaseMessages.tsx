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

import BusyButton from '../../../core/BusyButton.jsx';
import Form from '../../../core/Form.jsx';
import { useAppForm } from '../../../core/form.js';
import { api, formatDate } from '../../../core/api.js';
import { refresh } from '../../../core/loaded.js';
import { useToast } from '../../../core/toast.jsx';
import type { ApplyCase } from './useCaseSelection.js';
import type { Complaint } from '../types.js';
import type { StaffComplaintOut } from '../../../core/apiTypes/index.js';

const BLANK = { body: '', is_internal: false };

export default function CaseMessages({ selected, applyCase }: { selected: Complaint; applyCase: ApplyCase }) {
  const showToast = useToast();
  const form = useAppForm({
    values: BLANK,
    blankAfter: true,
    send: ({ body, is_internal }) => api<StaffComplaintOut>(`/api/complaints/${selected.id}/messages`, {
      method: 'POST',
      body: JSON.stringify({ body: body.trim(), is_internal }),
    }),
    done: async (updated, { is_internal }) => {
      applyCase(updated);
      showToast(
        is_internal ? 'Internal note added'
          : updated.complainant_emailed === false ? 'Message saved, but nobody was emailed: there is no email address, or email is not set up'
            : 'Message sent',
        'ok',
      );
      await refresh('/api/complaints');
    },
  });
  return (
    <details open={(selected.messages || []).length > 0} className="divided">
      <summary className="disclosure gap-below-sm">
        Messages &amp; Resident Updates ({(selected.messages || []).length})
      </summary>
      <div className="stack-md">
      {(selected.messages || []).map((m) => (
        <div
          key={m.id}
          className={`${m.is_internal ? 'box-warn' : 'surface'} box-pad small-text`}
        >
          <div className="head-row">
            <strong>{m.sender_username} {m.is_internal ? '(Internal Note)' : ''}</strong>
            <span className="muted small-text">{formatDate(m.created_at)}</span>
          </div>
          <div className="keep-lines">{m.body}</div>
        </div>
      ))}
      <Form of={form} className="stack-md">
        <label className="labelled-field">
          <span>Write an update for the complainant or an internal staff note</span>
          <textarea rows={2} {...form.register('body')} />
        </label>
        <div className="cluster-between">
          <label className="check-option">
            <input type="checkbox" className="fit-width" {...form.register('is_internal')} />
            <span>Internal note (hidden from resident &amp; public)</span>
          </label>
          <BusyButton type="submit" className="btn sm primary" busy={form.busy}>
            {form.busy ? 'Sending...' : 'Send Message'}
          </BusyButton>
        </div>
      </Form>
      </div>
    </details>
  );
}

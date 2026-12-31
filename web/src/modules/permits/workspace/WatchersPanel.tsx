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
import BusyButton from '../../../core/BusyButton.jsx';
import Form from '../../../core/Form.jsx';
import { api } from '../../../core/api.js';
import { useAppForm } from '../../../core/form.js';
import { useToast } from '../../../core/toast.jsx';
import type { PermitDetail, StaffUser } from '../detailTypes.js';
import type { PermitDetailOut } from '../../../core/apiTypes/index.js';

export default function WatchersPanel({ permit, within, staffUsers, onUpdated }: {
  permit: PermitDetail; within: string; staffUsers: StaffUser[]; onUpdated: (permit: PermitDetail) => void;
}) {
  const showToast = useToast();
  const form = useAppForm({
    values: { user_ids: (permit.watchers || []).map((w) => w.user_id) },
    record: permit.id,
    within,
    send: (values) => api<PermitDetailOut>(`/api/permits/${permit.id}/watchers`, { method: 'PUT', body: JSON.stringify(values) }),
    done: (updated) => {
      showToast('Permit watchers updated', 'ok');
      onUpdated(updated);
    },
  });
  const watcherIds = useWatch({ control: form.control, name: 'user_ids' });
  const withEmail = staffUsers.filter((u) => u.email);
  return (
    <details open={watcherIds.length > 0} className="divided">
      <summary className="disclosure-summary">
        Watchers (Per-Permit Email Notifications{watcherIds.length > 0 ? ` · ${watcherIds.length}` : ''})
      </summary>
      <div className="muted fine-print">
        Watched staff receive an email with what changed and a link to this permit on updates or document uploads.
      </div>
      {withEmail.length === 0 ? (
        <div className="muted fine-print">No active staff users with email addresses configured.</div>
      ) : (
        <Form of={form}>
          <div className="check-list form-block">
            {withEmail.map((u) => {
              const checked = watcherIds.includes(u.id);
              return (
                <label key={u.id} className="check-label">
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={() => form.set('user_ids', checked ? watcherIds.filter((id) => id !== u.id) : [...watcherIds, u.id])}
                  />
                  <span>{u.username}</span>
                  {(u.title || u.role) && <span className="muted fine-print">({u.title || u.role})</span>}
                </label>
              );
            })}
          </div>
          <BusyButton type="submit" className="btn sm" busy={form.busy}>
            {form.busy ? 'Saving…' : 'Save Watchers'}
          </BusyButton>
        </Form>
      )}
    </details>
  );
}

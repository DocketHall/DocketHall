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
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import { api } from '../../../core/api.js';
import type { PermitDetail, RecordForm, ShowToast, StaffUser } from '../detailTypes.js';
import type { PermitDetailOut } from '../../../core/apiTypes/index.js';

type Watchers = RecordForm<{ ids: number[] }>;

function WatcherChoices({ staff, watchers }: { staff: StaffUser[]; watchers: Watchers }) {
  const watcherIds = watchers.form.ids;
  return (
    <div className="check-list form-block">
      {staff.map((u) => {
        const checked = watcherIds.includes(u.id);
        return (
          <label key={u.id} className="check-label">
            <input
              type="checkbox"
              checked={checked}
              onChange={() => watchers.setForm((prev) => ({
                ids: checked ? prev.ids.filter((id) => id !== u.id) : [...prev.ids, u.id],
              }))}
            />
            <span>{u.username}</span>
            {(u.title || u.role) && <span className="muted fine-print">({u.title || u.role})</span>}
          </label>
        );
      })}
    </div>
  );
}

export default function WatchersPanel({ permit, staffUsers, watchers, watchersBusy, setWatchersBusy, onUpdated, showToast }: {
  permit: PermitDetail; staffUsers: StaffUser[]; watchers: Watchers; watchersBusy: boolean;
  setWatchersBusy: (busy: boolean) => void; onUpdated: (permit: PermitDetail) => void; showToast: ShowToast;
}) {
  const watcherIds = watchers.form.ids;
  const [saveError, setSaveError] = useState<unknown>(null);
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
        <>
          <WatcherChoices staff={withEmail} watchers={watchers} />
          <FormError error={saveError} />
          <BusyButton
            type="button"
            className="btn sm"
            busy={watchersBusy}
            onClick={async () => {
              setSaveError(null);
              setWatchersBusy(true);
              try {
                const updated = await api<PermitDetailOut>(`/api/permits/${permit.id}/watchers`, {
                  method: 'PUT',
                  body: JSON.stringify({ user_ids: watcherIds }),
                });
                watchers.markSaved();
                showToast('Permit watchers updated', 'ok');
                onUpdated(updated);
              } catch (err) {
                setSaveError(err);
              } finally {
                setWatchersBusy(false);
              }
            }}
          >
            {watchersBusy ? 'Saving…' : 'Save Watchers'}
          </BusyButton>
        </>
      )}
    </details>
  );
}

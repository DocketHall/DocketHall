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
import BusyButton from '../../../core/BusyButton.jsx';
import { api } from '../../../core/api.js';

function WatcherChoices({ staff, watchers }) {
  const watcherIds = watchers.form.ids;
  return (
    <div className="u-display-flex u-flex-wrap-wrap u-gap-0p45rem-0p85rem u-margin-bottom-0p55rem">
      {staff.map((u) => {
        const checked = watcherIds.includes(u.id);
        return (
          <label key={u.id} className="u-display-inline-flex u-align-items-center u-gap-0p3rem u-font-size-0p84rem u-cursor-pointer">
            <input
              type="checkbox"
              checked={checked}
              onChange={() => watchers.setForm((prev) => ({
                ids: checked ? prev.ids.filter((id) => id !== u.id) : [...prev.ids, u.id],
              }))}
            />
            <span>{u.username}</span>
            {(u.title || u.role) && <span className="muted u-font-size-0p76rem">({u.title || u.role})</span>}
          </label>
        );
      })}
    </div>
  );
}

export default function WatchersPanel({ permit, staffUsers, watchers, watchersBusy, setWatchersBusy, onUpdated, showToast }) {
  const watcherIds = watchers.form.ids;
  const withEmail = staffUsers.filter((u) => u.email);
  return (
    <details open={watcherIds.length > 0} className="u-margin-top-0p9rem u-padding-top-0p85rem u-border-top-1px-solid-slate-200">
      <summary className="u-cursor-pointer u-font-weight-600 u-font-size-0p9rem u-margin-bottom-0p25rem">
        Watchers (Per-Permit Email Notifications{watcherIds.length > 0 ? ` · ${watcherIds.length}` : ''})
      </summary>
      <div className="muted u-font-size-0p8rem u-margin-bottom-0p5rem">
        Watched staff receive an email with what changed and a link to this permit on updates or document uploads.
      </div>
      {withEmail.length === 0 ? (
        <div className="muted u-font-size-0p82rem">No active staff users with email addresses configured.</div>
      ) : (
        <>
          <WatcherChoices staff={withEmail} watchers={watchers} />
          <BusyButton
            type="button"
            className="btn sm"
            busy={watchersBusy}
            onClick={async () => {
              setWatchersBusy(true);
              try {
                const updated = await api(`/api/permits/${permit.id}/watchers`, {
                  method: 'PUT',
                  body: JSON.stringify({ user_ids: watcherIds }),
                });
                watchers.markSaved();
                showToast('Permit watchers updated', 'ok');
                onUpdated(updated);
              } catch (err) {
                showToast(err.message, 'error');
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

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
    <div style={{ display: 'flex', flexWrap: 'wrap', gap: '.45rem .85rem', marginBottom: '.55rem' }}>
      {staff.map((u) => {
        const checked = watcherIds.includes(u.id);
        return (
          <label key={u.id} style={{ display: 'inline-flex', alignItems: 'center', gap: '.3rem', fontSize: '.84rem', cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={checked}
              onChange={() => watchers.setForm((prev) => ({
                ids: checked ? prev.ids.filter((id) => id !== u.id) : [...prev.ids, u.id],
              }))}
            />
            <span>{u.username}</span>
            {(u.title || u.role) && <span className="muted" style={{ fontSize: '.76rem' }}>({u.title || u.role})</span>}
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
    <details open={watcherIds.length > 0} style={{ marginTop: '.9rem', paddingTop: '.85rem', borderTop: '1px solid #e2e8f0' }}>
      <summary style={{ cursor: 'pointer', fontWeight: 600, fontSize: '.9rem', marginBottom: '.25rem' }}>
        Watchers (Per-Permit Email Notifications{watcherIds.length > 0 ? ` · ${watcherIds.length}` : ''})
      </summary>
      <div className="muted" style={{ fontSize: '.8rem', marginBottom: '.5rem' }}>
        Watched staff receive an email with what changed and a link to this permit on updates or document uploads.
      </div>
      {withEmail.length === 0 ? (
        <div className="muted" style={{ fontSize: '.82rem' }}>No active staff users with email addresses configured.</div>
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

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
import { api } from '../../../core/api.js';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import type { PermitDetail, StaffUser } from '../detailTypes.js';

/** Adds a review step to the permit. */
export default function WorkflowStepForm({ permit, staffUsers, busy, setBusy, onUpdated }: {
  permit: PermitDetail; staffUsers: StaffUser[]; busy: boolean; setBusy: (busy: boolean) => void; onUpdated: (permit: PermitDetail) => void;
}) {
  const [stepError, setStepError] = useState<unknown>(null);
  const [wfName, setWfName] = useState('');
  const [wfAssign, setWfAssign] = useState('');

  return (
    <form
      className="row entry-form"
      onSubmit={async (e) => {
        e.preventDefault();
        setStepError(null);
        if (!wfName.trim()) return;
        setBusy(true);
        try {
          const match = staffUsers.find((u) => u.username === wfAssign.trim());
          const updated = await api<PermitDetail>(`/api/permits/${permit.id}/workflow`, {
            method: 'POST',
            body: JSON.stringify({
              step_name: wfName.trim(),
              department: match?.title || '',
              assigned_to: wfAssign.trim(),
            }),
          });
          setWfName('');
          setWfAssign('');
          onUpdated(updated);
        } catch (err) {
          setStepError(err);
        } finally {
          setBusy(false);
        }
      }}
    >
      <FormError error={stepError} />
      <div className="field field-wide">
        <label htmlFor="permitworkflowtab-review-step">Review Step (required)</label>
        <input id="permitworkflowtab-review-step" placeholder="e.g. Zoning Review, Plan Check, Engineering" required name="step_name" value={wfName} onChange={(e) => setWfName(e.target.value)} />
      </div>
      <div className="field field-grow">
        <label htmlFor="permitworkflowtab-assignee">Assignee</label>
        {staffUsers.length > 0 ? (
          <select id="permitworkflowtab-assignee"
            name="assigned_to" value={wfAssign}
            onChange={(e) => setWfAssign(e.target.value)}
          >
            <option value="">Unassigned</option>
            {staffUsers.map((u) => (
              <option key={u.id} value={u.username}>
                {u.title ? `${u.title} (${u.username})` : u.username}
              </option>
            ))}
          </select>
        ) : (
          <input id="permitworkflowtab-assignee" placeholder="e.g. City Engineer" name="assigned_to" value={wfAssign} onChange={(e) => setWfAssign(e.target.value)} />
        )}
      </div>
      <BusyButton type="submit" className="btn sm primary" busy={busy}>Add Step</BusyButton>
    </form>
  );
}

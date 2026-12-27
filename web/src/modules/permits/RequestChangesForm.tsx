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

import { withTold } from '../../core/mailStatus.js';
import RequiredMark from '../../core/RequiredMark.jsx';
import React, { useId, useState } from 'react';
import { api } from '../../core/api.js';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import { useToast } from '../../core/toast.jsx';
import type { PermitRecord, WorkflowStep } from './types.js';

type Emailed = { told?: string };

/** Tells the applicant what to change and moves the permit to Needs Info. */
interface RequestChangesFormProps<P> {
  permit: Pick<PermitRecord, 'id'>;
  step?: Pick<WorkflowStep, 'id'> | null;
  onUpdated: (permit: P) => void;
  onClose: () => void;
}

/** `P` is the permit as the caller reads it; the server answers with the whole permit. */
export default function RequestChangesForm<P = PermitRecord>({ permit, step = null, onUpdated, onClose }: RequestChangesFormProps<P>) {
  const id = useId();
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const showToast = useToast();

  return (
    <form
      className="gap-above-sm"
      onSubmit={async (e) => {
        e.preventDefault();
        const text = message.trim();
        if (!text || busy) return;
        setBusy(true);
        setError(null);
        try {
          const updated = step
            ? await api<P & Emailed>(`/api/permits/${permit.id}/workflow/${step.id}`, {
              method: 'PATCH',
              body: JSON.stringify({ status: 'revisions_required', applicant_message: text }),
            })
            : await api<P & Emailed>(`/api/permits/${permit.id}`, {
              method: 'PATCH',
              body: JSON.stringify({ status: 'needs_info', review_notes: text }),
            });
          showToast(withTold('Changes requested', updated), 'ok');
          onClose();
          onUpdated(updated);
        } catch (err) {
          setError(err);
          setBusy(false);
        }
      }}
    >
      <FormError error={error} />
      <div className="field">
        <label htmlFor={id}>What must the applicant change?<RequiredMark /></label>
        <textarea
          id={id}
          rows={3}
          required
          value={message}
          onChange={(e) => setMessage(e.target.value)}
          aria-describedby={`${id}-hint`}
        />
        <span id={`${id}-hint`} className="muted small-text">
          Emailed to the applicant and shown on their permit. It replaces the current review notes.
        </span>
      </div>
      <div className="actions gap-above-sm">
        <BusyButton type="submit" className="btn sm primary" busy={busy}>Send Request</BusyButton>
        <button type="button" className="btn sm" onClick={onClose}>Cancel</button>
      </div>
    </form>
  );
}

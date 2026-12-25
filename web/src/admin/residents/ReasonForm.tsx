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
import BusyButton from '../../core/BusyButton.jsx';
import Field from '../../core/Field.jsx';
import FormError from '../../core/FormError.jsx';

interface ReasonFormProps {
  label: string;
  sendLabel: string;
  onSend: (reason: string) => Promise<void>;
  onCancel: () => void;
}

/** Asks why, before something is refused or ended. `onSend` gets the reason, and rejects when it did not work. */
export default function ReasonForm({ label, sendLabel, onSend, onCancel }: ReasonFormProps) {
  const [reason, setReason] = useState('');
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  const send = async (e: React.FormEvent) => {
    e.preventDefault();
    if (busy) return;
    setError(null);
    setBusy(true);
    try {
      await onSend(reason);
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  };

  return (
    <form className="form-stack" onSubmit={send} aria-label={label}>
      <Field label="Reason" hint="The resident sees this." required>
        <input name="reason" autoFocus maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} />
      </Field>
      <FormError error={error} />
      <div className="form-actions">
        <BusyButton type="submit" className="btn danger" busy={busy}>{sendLabel}</BusyButton>
        <button type="button" className="btn" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}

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
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import { useToast } from '../../core/toast.jsx';

interface TellApplicantFormProps<P> {
  /** What the person is asked to write. */
  question: string;
  button: string;
  /** Said once it is saved. */
  done: string;
  save: (text: string) => Promise<P & { told?: string }>;
  onUpdated: (permit: P) => void;
  onClose: () => void;
}

/** A decision that goes to the applicant with words of the city's own. `P` is the permit as the caller reads it. */
export default function TellApplicantForm<P>({ question, button, done, save, onUpdated, onClose }: TellApplicantFormProps<P>) {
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
          const updated = await save(text);
          showToast(withTold(done, updated), 'ok');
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
        <label htmlFor={id}>{question}<RequiredMark /></label>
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
        <BusyButton type="submit" className="btn sm primary" busy={busy}>{button}</BusyButton>
        <button type="button" className="btn sm" onClick={onClose}>Cancel</button>
      </div>
    </form>
  );
}

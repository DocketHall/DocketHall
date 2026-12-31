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
import BusyButton from '../../core/BusyButton.jsx';
import Field from '../../core/Field.jsx';
import Form from '../../core/Form.jsx';
import { useAppForm } from '../../core/form.js';

interface ReasonFormProps {
  label: string;
  sendLabel: string;
  /** Gets the reason, and rejects when it did not work. */
  send: (reason: string) => Promise<unknown>;
  onSent: () => void;
  onCancel: () => void;
}

/** Asks why, before something is refused or ended. */
export default function ReasonForm({ label, sendLabel, send, onSent, onCancel }: ReasonFormProps) {
  const form = useAppForm({ values: { reason: '' }, send: ({ reason }) => send(reason), done: onSent });
  return (
    <Form of={form} className="form-stack" aria-label={label}>
      <Field label="Reason" hint="The resident sees this." required>
        <input autoFocus maxLength={500} {...form.register('reason')} />
      </Field>
      <div className="form-actions">
        <BusyButton type="submit" className="btn danger" busy={form.busy}>{sendLabel}</BusyButton>
        <button type="button" className="btn" onClick={onCancel}>Cancel</button>
      </div>
    </Form>
  );
}

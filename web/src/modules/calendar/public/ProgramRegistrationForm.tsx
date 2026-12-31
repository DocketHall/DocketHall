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
import Form from '../../../core/Form.jsx';
import ProgramRegistrationFields from './ProgramRegistrationFields.jsx';
import { feeText } from '../../../core/money.js';
import type { AppForm } from '../../../core/form.js';
import type { RegistrationDraft } from './useProgramRegistration.js';
import type { Program } from '../types.js';

export default function ProgramRegistrationForm({
  program: selectedProg, single, form, onCancel,
}: {
  program: Program;
  single: boolean;
  form: AppForm<RegistrationDraft>;
  onCancel: () => void;
}) {
  return (
    <Form of={form} className="form-stack gap-above">
      <div className="between">
        <h3 id="prog-reg-form-heading" tabIndex={-1}>
          {selectedProg.is_full ? 'Join Waitlist' : 'Register'}: {selectedProg.title} ({feeText(selectedProg.fee_amount)})
        </h3>
        {!single && <button type="button" className="btn sm" onClick={onCancel}>Cancel</button>}
      </div>
      <ProgramRegistrationFields form={form} />
      <div className="form-actions">
        <BusyButton type="submit" className="btn primary" busy={form.busy}>
          {form.busy ? 'Submitting…' : (selectedProg.is_full ? 'Submit Waitlist Request' : 'Complete Registration')}
        </BusyButton>
      </div>
    </Form>
  );
}

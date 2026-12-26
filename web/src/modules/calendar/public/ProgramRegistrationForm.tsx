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
import FormError from '../../../core/FormError.jsx';
import ProgramRegistrationFields from './ProgramRegistrationFields.jsx';
import { shownFee } from '../../../core/money.js';
import type { ChangeEvent, FormEvent } from 'react';
import type { RegistrationDraft } from './ProgramRegistrationFields.jsx';
import type { RegistrationNotice } from './RegistrationMessage.jsx';
import type { Program } from '../types.js';

export default function ProgramRegistrationForm({
  program: selectedProg, single, regForm, setReg, regMsg, submitting, submitRegistration, onCancel,
}: {
  program: Program;
  single: boolean;
  regForm: RegistrationDraft;
  setReg: (e: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => void;
  regMsg: RegistrationNotice | null;
  submitting: boolean;
  submitRegistration: (e: FormEvent) => void;
  onCancel: () => void;
}) {
  return (
    <form onSubmit={submitRegistration} className="form-stack gap-above">
      <div className="between">
        <h3 id="prog-reg-form-heading" tabIndex={-1}>
          {selectedProg.is_full ? 'Join Waitlist' : 'Register'}: {selectedProg.title} ({shownFee(selectedProg.fee_amount)})
        </h3>
        {!single && <button type="button" className="btn sm" onClick={onCancel}>Cancel</button>}
      </div>
      <ProgramRegistrationFields regForm={regForm} setReg={setReg} />
      <FormError error={regMsg?.field ? (regMsg.error || regMsg.text) : null} />
      <div className="form-actions">
        <BusyButton type="submit" className="btn primary" busy={submitting}>
          {submitting ? 'Submitting…' : (selectedProg.is_full ? 'Submit Waitlist Request' : 'Complete Registration')}
        </BusyButton>
      </div>
    </form>
  );
}

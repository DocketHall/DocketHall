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
import AnswerList from '../../../core/AnswerList.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import type { ComponentProps, Ref } from 'react';
import type { ApplicationForm } from './useApplicationFields.js';

/** The last page of an application: everything that will be sent, and the only button that sends it. */
export default function CheckAnswers({ headingRef, sections, form, unavailable, onChange, onSend }: {
  headingRef?: Ref<HTMLHeadingElement>;
  sections: ComponentProps<typeof AnswerList>['sections'];
  form: ApplicationForm;
  unavailable?: boolean;
  onChange: (section: string) => void;
  onSend: () => void;
}) {
  const { submitting, correcting, err } = form;
  return (
    <div className="answers-page">
      <h1 ref={headingRef}>Check Your Answers</h1>
      <p>Nothing has been sent yet. Read your answers, change what is wrong, then {correcting ? 'send the application back to the city' : 'submit your application'}.</p>
      <AnswerList sections={sections} onChange={onChange} />
      <FormError error={err} />
      <div className="form-actions">
        <BusyButton type="button" className="btn primary" busy={submitting} unavailable={unavailable} onClick={onSend}>
          {submitting ? 'Submitting…' : correcting ? 'Send Back to City' : 'Submit Permit Application'}
        </BusyButton>
      </div>
    </div>
  );
}

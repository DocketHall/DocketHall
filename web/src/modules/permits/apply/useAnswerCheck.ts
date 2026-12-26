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

import { useLayoutEffect, useRef } from 'react';
import { validationError } from '../../../core/http.js';
import { focusElement } from '../../../core/useViewFocus.js';
import { sectionId } from './ApplicationSection.jsx';
import { projectValueProblem } from '../permitFees.js';
import type { ApplicationForm } from './useApplicationFields.js';

/** The server's `validate_optional_phone`, in api/app/phone_numbers.py. */
export function phoneProblem(text: string) {
  const clean = text.trim();
  if (!clean) return '';
  const number = clean.replace(/\s*(?:ext\.?|extension|x)\s*\d{1,8}\s*$/i, '');
  const digits = number.replace(/\D/g, '').length;
  return /^[0-9 +().\-/]+$/.test(number) && digits >= 7 && digits <= 15 ? '' : 'Enter a phone number, such as 651-555-0100, or leave it empty';
}

/** What must be fixed before the answers are worth reading back, or null. */
export function unfinished(
  { typeId, useId, applicantEmail, applicantPhone, estValue }: Pick<ApplicationForm, 'typeId' | 'useId' | 'applicantEmail' | 'applicantPhone' | 'estValue'>,
  needsContact?: boolean,
) {
  const value = projectValueProblem(estValue);
  const phone = phoneProblem(applicantPhone);
  const missing = [
    ...(typeId ? [] : [{ loc: ['body', 'permit_type_id'], msg: 'Choose a permit type' }]),
    ...(useId ? [] : [{ loc: ['body', 'permit_use_id'], msg: 'Choose what the permit is for' }]),
    ...(!needsContact || applicantEmail.trim() || applicantPhone.trim() ? [] : [
      { loc: ['body', 'applicant_email'], msg: 'Enter an email or a phone number, so the city can reply to you' },
      { loc: ['body', 'applicant_phone'], msg: '' },
    ]),
    ...(phone ? [{ loc: ['body', 'applicant_phone'], msg: phone }] : []),
    ...(value ? [{ loc: ['body', 'estimated_value'], msg: value }] : []),
  ];
  return missing.length ? validationError(missing) : null;
}

/** Moves between the form and the page that shows its answers, with focus on what was opened. */
export function useAnswerCheck({ form, needsContact }: { form: ApplicationForm; needsContact?: boolean }) {
  const { checking, setChecking, setErr } = form;
  const headingRef = useRef<HTMLHeadingElement>(null);
  const returnTo = useRef('');

  useLayoutEffect(() => {
    if (checking) {
      focusElement(headingRef.current);
    } else if (returnTo.current) {
      focusElement(document.getElementById(sectionId(returnTo.current)));
      returnTo.current = '';
    }
  }, [checking]);

  const check = () => {
    const error = unfinished(form, needsContact);
    setErr(error);
    if (!error) setChecking(true);
  };
  const change = (section: string) => {
    returnTo.current = section;
    setErr(null);
    setChecking(false);
  };
  return { headingRef, check, change };
}

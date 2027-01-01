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
import type { Application, ApplicationForm } from './application.js';

/**
 * What must be fixed before the answers are worth reading back, or null.
 * With `insured`, a contractor who does the work must be named: without a name, the owner does it and no insurance is asked for.
 */
export function unfinished({ permit_type_id, permit_use_id, estimated_value, performed_by, contractor_id, contractor_name }: Application, insured = false) {
  const unnamed = insured && performed_by === 'contractor' && !contractor_id && !contractor_name.trim();
  const value = projectValueProblem(estimated_value);
  const missing = [
    ...(permit_type_id ? [] : [{ loc: ['body', 'permit_type_id'], msg: 'Choose a permit type' }]),
    ...(permit_use_id ? [] : [{ loc: ['body', 'permit_use_id'], msg: 'Choose what the permit is for' }]),
    ...(unnamed ? [{ loc: ['body', 'contractor_name'], msg: 'Name the contractor, or choose Owner / Self-Performed' }] : []),
    ...(value ? [{ loc: ['body', 'estimated_value'], msg: value }] : []),
  ];
  return missing.length ? validationError(missing) : null;
}

/** Moves between the form and the page that shows its answers, with focus on what was opened. */
export function useAnswerCheck(form: ApplicationForm, checking: boolean, setChecking: (checking: boolean) => void, insured: boolean) {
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
    const error = unfinished(form.getValues(), insured);
    form.setError(error);
    if (!error) setChecking(true);
  };
  const change = (section: string) => {
    returnTo.current = section;
    form.setError(null);
    setChecking(false);
  };
  return { headingRef, check, change };
}

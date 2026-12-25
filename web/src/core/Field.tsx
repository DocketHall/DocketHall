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

import React, { Children, cloneElement, useId } from 'react';
import type { ReactElement, ReactNode } from 'react';

interface ControlProps {
  id?: string;
  'aria-describedby'?: string;
  required?: boolean;
}

interface FieldProps {
  label: ReactNode;
  hint?: ReactNode;
  required?: boolean;
  className?: string;
  children: ReactElement;
}
import RequiredMark from './RequiredMark.jsx';

/**
 * One form field: a visible label, the control, and an optional hint, laid out by
 * `.form-stack` (styles/components-forms.css) so that fields line up.
 *
 * The control is the single child. It is given an id (its own, or a generated one), tied
 * to the label, and described by the hint. `required` adds the visible "(required)" and the
 * attribute; say "(optional)" in the label text itself where a form marks optional fields.
 */
export default function Field({ label, hint, required = false, className = '', children }: FieldProps) {
  const autoId = useId();
  // Children.only forgets what the element's props are.
  const control = Children.only(children) as ReactElement<ControlProps>;
  const id = control.props.id || autoId;
  const hintId = hint ? `${id}-hint` : undefined;
  const describedBy = [control.props['aria-describedby'], hintId].filter(Boolean).join(' ') || undefined;
  return (
    <div className={`field ${className}`.trim()}>
      <label htmlFor={id}>{label}{required && <RequiredMark />}</label>
      {cloneElement(control, { id, 'aria-describedby': describedBy, ...(required ? { required: true } : {}) })}
      {hint && <p className="field-hint" id={hintId}>{hint}</p>}
    </div>
  );
}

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

import React, { useId, useState } from 'react';
import type { ReactNode } from 'react';
import { useUnsavedChanges } from '../../../core/unsavedChanges.js';

interface AddNameProps {
  /** What is added, in lower case, such as "category". */
  kind: string;
  label: string;
  /** The label with an example, which the empty box shows too. */
  hint: string;
  buttonLabel: string;
  value: string;
  onChange: (value: string) => void;
  /** The names already on the list. */
  names: string[];
  onAdd: (name: string) => void;
  className?: string;
  children?: ReactNode;
}

/** A box and button that add a name to a list, and say why a name was not added. */
export default function AddName({ kind, label, hint, buttonLabel, value, onChange, names, onAdd, className = 'row gap-below', children }: AddNameProps) {
  const [problem, setProblem] = useState('');
  const problemId = useId();
  useUnsavedChanges(Boolean(value.trim()));
  const add = () => {
    const name = value.trim();
    const listed = names.find((n) => n.toLowerCase() === name.toLowerCase());
    if (!name) setProblem(`Type the name of the ${kind} first.`);
    else if (listed) setProblem(`"${listed}" is already on the list.`);
    else {
      setProblem('');
      onAdd(name);
      onChange('');
    }
  };
  return (
    <>
      <div className={className}>
        <div className="field field-lg">
          <label className="labelled-field">
            <span>{label}</span>
            <input
              aria-label={hint}
              aria-invalid={problem ? true : undefined}
              aria-describedby={problem ? problemId : undefined}
              placeholder={hint}
              value={value}
              onChange={(e) => { onChange(e.target.value); setProblem(''); }}
              onKeyDown={(e) => {
                if (e.key !== 'Enter') return;
                e.preventDefault();
                add();
              }}
            />
          </label>
        </div>
        {children}
        <button type="button" className="btn sm" onClick={add}>{buttonLabel}</button>
      </div>
      {problem && <div id={problemId} className="error-msg gap-below" role="alert">{problem}</div>}
    </>
  );
}

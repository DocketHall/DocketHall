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
import { choiceLabel } from './filterChoices.js';
import type { FilterChoice } from './filterChoices.js';

interface FilterProps<T> {
  /** What the choices are for, said by a screen reader. */
  label: string;
  choices: FilterChoice<T>[];
  value: string;
  onChange: (id: string) => void;
  /** The rows that every other filter on the screen leaves. Each choice then shows how many of them it takes. */
  rows?: T[];
  className?: string;
}

/** A row of buttons of which one is chosen: a filter, or the views of a page. Show the rows with `rowsFor`. */
export default function FilterChips<T = never>({ label, choices, value, onChange, rows, className = 'actions' }: FilterProps<T>) {
  return (
    <div className={className} role="group" aria-label={label}>
      {choices.map((choice) => (
        <button
          key={choice.id}
          type="button"
          className="category-chip"
          aria-pressed={value === choice.id}
          onClick={() => onChange(choice.id)}
        >
          {choiceLabel(choice, rows)}
        </button>
      ))}
    </div>
  );
}

/** The same as a drop-down, for more choices than fit in a row. */
export function FilterSelect<T = never>({ label, choices, value, onChange, rows, className, id }: FilterProps<T> & { id?: string }) {
  return (
    <select id={id} aria-label={id ? undefined : label} className={className} value={value} onChange={(e) => onChange(e.target.value)}>
      {choices.map((choice) => <option key={choice.id} value={choice.id}>{choiceLabel(choice, rows)}</option>)}
    </select>
  );
}

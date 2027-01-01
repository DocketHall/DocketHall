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
import type { InputHTMLAttributes } from 'react';
import { useRowDraft } from './useRowDraft.js';
import { useUnsavedChanges } from './unsavedChanges.js';

type RowTextBoxProps = Omit<InputHTMLAttributes<HTMLInputElement>, 'value' | 'defaultValue' | 'onChange' | 'onBlur'> & {
  'aria-label': string;
  saved: string | null | undefined;
  /**
   * Called with the text without spaces around it, when the box is left and the text has changed. `was` is what the box
   * held before the person typed, for `opened` of the request that saves.
   */
  onSave: (next: string, was: string) => unknown;
};

/** A text box in a row that saves by itself when it is left. */
export default function RowTextBox({ 'aria-label': label, saved, onSave, ...input }: RowTextBoxProps) {
  const draft = useRowDraft(saved || '');
  useUnsavedChanges(draft.changed);
  return (
    <input
      {...input}
      aria-label={label}
      value={draft.value}
      onChange={(e) => draft.set(e.target.value)}
      onBlur={() => {
        const next = draft.value.trim();
        if (draft.changed) void draft.commit(() => (next === (saved || '') ? null : onSave(next, draft.was)));
      }}
    />
  );
}

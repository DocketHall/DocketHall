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
import Field from '../../../core/Field.jsx';
import { wordChoices } from '../../../core/words.js';
import type { ComponentProps } from 'react';

/** What a motion needs to pass. The server checks a passed motion against it. */
export default function VoteNeededField(props: ComponentProps<'select'>) {
  return (
    <Field label="Vote Needed" className="field-sm">
      <select {...props}>
        <option value="">More ayes than nays</option>
        {wordChoices('vote_needed').map(({ value, label }) => <option key={value} value={value}>{label}</option>)}
      </select>
    </Field>
  );
}

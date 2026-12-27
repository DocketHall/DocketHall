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
import { inWords, wordChoices } from './words.js';
import type { WordKind } from './words.js';

/** The choices of a menu of stored codes: all of a kind, or `only` some, in their given order. */
export default function WordOptions({ kind, only }: { kind: WordKind; only?: string[] }) {
  const codes = only || wordChoices(kind).map((choice) => choice.value);
  return <>{codes.map((code) => <option key={code} value={code}>{inWords(kind, code)}</option>)}</>;
}

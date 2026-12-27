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

import { useState } from 'react';
import { publicFetch } from './publicFetch.js';
import { validationError } from './http.js';
import type { JsonAnswer } from './types.js';

export type StatusLookupState<T> = ReturnType<typeof useStatusLookup<T>>;

/**
 * Looking up something that was sent in, by the number the person was given. StatusLookup draws it.
 * @param url The public address that answers
 * @param param What the address calls the number. The answer has it under the same name.
 * @param onFound Called with what was found, for a page that shows it in its own way
 */
export function useStatusLookup<T = JsonAnswer>(url: string, param: string, onFound?: (found: T) => void) {
  const [number, setNumber] = useState('');
  const [found, setFound] = useState<T | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  /** Look up the number in the box, or the one a link names. */
  async function lookUp(named = number) {
    if (busy) return;
    const asked = named.trim();
    setNumber(named);
    setError(null);
    setFound(null);
    if (!asked) {
      setError(validationError([{ loc: ['query', param], msg: 'Enter the number you were given.' }]));
      return;
    }
    setBusy(true);
    try {
      const answer = await publicFetch<T>(`${url}?${param}=${encodeURIComponent(asked)}`, { fallback: 'The status could not be checked. Please try again.' });
      setFound(answer);
      onFound?.(answer);
    } catch (err) {
      setError(validationError([{ loc: ['query', param], msg: (err as Error).message }])); // publicFetch throws nothing else
    } finally {
      setBusy(false);
    }
  }

  return { param, number, setNumber, found, setFound, error, setError, busy, lookUp };
}

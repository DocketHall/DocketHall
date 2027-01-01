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
import type { ReactNode } from 'react';
import BusyButton from './BusyButton.jsx';
import Field from './Field.jsx';
import FormError from './FormError.jsx';
import LiveStatus from './LiveStatus.jsx';
import StatusBadge from './StatusBadge.jsx';
import type { StatusLookupState } from './useStatusLookup.js';
import type { WordKind } from './words.js';

interface StatusLookupProps<T> {
  lookup: StatusLookupState<T>;
  heading?: ReactNode;
  label: string;
  /** Where the number is from, with an example of one. */
  hint: string;
  className?: string;
  /** Which list of words the status comes from. Without it, the page shows what was found somewhere else. */
  kind?: WordKind;
  /** What the number is for, between it and its status. */
  about?: (found: T) => ReactNode;
  /** What follows the status. */
  children?: (found: T) => ReactNode;
}

/**
 * "Check on a request": the number, and what became of it. Its own form, so that Enter in the box checks the
 * status and never sends the form beside it. The result is read out as it is written, in words.
 */
export default function StatusLookup<T extends { status?: string | null }>({
  lookup, heading, label, hint, className = '', kind, about, children,
}: StatusLookupProps<T>) {
  const { param, number, setNumber, found, error, busy, lookUp } = lookup;
  return (
    // eslint-disable-next-line no-restricted-syntax -- it only looks something up
    <form className={`form-stack ${className}`.trim()} onSubmit={(e) => { e.preventDefault(); void lookUp(); }} noValidate>
      {heading}
      <Field label={label} hint={hint} required>
        <input name={param} autoComplete="off" spellCheck={false} maxLength={64} value={number} onChange={(e) => setNumber(e.target.value)} />
      </Field>
      <FormError error={error} />
      <div className="form-actions">
        <BusyButton type="submit" className="btn" busy={busy}>{busy ? 'Checking…' : 'Check Status'}</BusyButton>
      </div>
      {kind && (
        <LiveStatus className="form-success">
          {found && (
            <>
              <p>
                <strong className="reference">{String(found[param as keyof T])}</strong>
                {about && <> — {about(found)}</>}{' '}
                <StatusBadge kind={kind} status={found.status} />
              </p>
              {children?.(found)}
            </>
          )}
        </LiveStatus>
      )}
    </form>
  );
}

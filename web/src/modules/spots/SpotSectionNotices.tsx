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
import LoadError from '../../core/LoadError.jsx';

/** What happened to the reservation, whatever step is showing. */
export function SpotSectionNotices({ notice, problem, periodsError, onRetry, confirming }: {
  notice: string; problem: string; periodsError: string; onRetry: () => void; confirming: boolean;
}) {
  return (
    <>
      {notice && <p role="status">{notice}</p>}
      {problem && <div role="alert" className="error-msg">{problem}</div>}
      {periodsError && <LoadError message={`What is on sale could not be loaded: ${periodsError}`} onRetry={onRetry} />}
      {confirming && <p role="status">Confirming your payment…</p>}
    </>
  );
}

/** Stands in for the map while there is nothing to choose from. */
export function SpotSaleStatus({ periods, periodsError, notice }: { periods: unknown[] | null; periodsError: string; notice: string }) {
  return (
    <>
      {!periods && !periodsError && <p className="muted" role="status">Loading what is on sale…</p>}
      {periods?.length === 0 && !notice && <p>Nothing is on sale here right now.</p>}
    </>
  );
}

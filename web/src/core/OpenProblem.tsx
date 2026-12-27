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
import LoadError from './LoadError.jsx';
import NotFoundNote from './NotFoundNote.jsx';
import type { OpenedByAddress } from './useDetailFromUrl.js';

/** Why the record in the address is not open: there is none, or it could not be read. For what `useDetailFromUrl` returns. */
export default function OpenProblem({ opened, what, hint }: { opened: OpenedByAddress; what: string; hint?: string }) {
  if (opened.missing) return <NotFoundNote what={what} hint={hint} />;
  return opened.failed ? <LoadError message={`That ${what} could not be opened: ${opened.failed}`} onRetry={opened.retry} /> : null;
}

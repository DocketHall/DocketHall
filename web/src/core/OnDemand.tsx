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

import React, { Suspense } from 'react';
import type { ReactNode } from 'react';
import ErrorBoundary, { PartMissing } from './ErrorBoundary.jsx';

/** Around a dialog whose code is fetched when it is first opened (`React.lazy`), so that no page waits for it at the start. */
export default function OnDemand({ children }: { children: ReactNode }) {
  return <ErrorBoundary fallback={<PartMissing />}><Suspense fallback={null}>{children}</Suspense></ErrorBoundary>;
}

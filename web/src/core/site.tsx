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
import { createRoot } from 'react-dom/client';
import { createBrowserRouter } from 'react-router';
import { RouterProvider } from 'react-router/dom';
import ErrorBoundary from './ErrorBoundary.jsx';
import { watchRequiredFields } from './emptyRequiredFields.js';
import LeaveGuard from './LeaveGuard.jsx';
import { watchForUpdates } from './siteUpdated.js';

/** Start a whole site in the element `rootId`: the public site or the workspace. */
export function startSite(rootId: string, site: ReactNode) {
  watchForUpdates();
  watchRequiredFields();
  // One route: which page an address shows depends on the city's features and on who is signed in, so the site decides.
  const router = createBrowserRouter([{ path: '*', element: <><LeaveGuard />{site}</> }]);
  createRoot(document.getElementById(rootId)!).render(
    <React.StrictMode>
      <ErrorBoundary>
        {/* A page that is still loading shows that it is, instead of the page before it. */}
        <RouterProvider router={router} useTransitions={false} />
      </ErrorBoundary>
    </React.StrictMode>,
  );
}

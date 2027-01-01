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
import ErrorBoundary from '../ErrorBoundary.jsx';
import LoadError from '../LoadError.jsx';
import type { Navigate } from '../componentTypes.js';
import type { ModuleStatusPayload, UserPayload } from '../types.js';
import type { ResolvedPage } from '../componentTypes.js';
import LoadingSkeleton from '../LoadingSkeleton.jsx';
import FeatureOff from '../FeatureOff.jsx';

const HOME_NAMES: Record<string, string> = { 'my-account': 'My Account', 'action-items': 'Action Items' };

/** The page itself, or why there is none. */
interface PageBodyProps {
  switchedOff: boolean;
  path: string;
  resolved?: ResolvedPage | null;
  routeMissing: boolean;
  startup: string;
  startWorkspace: () => void;
  me?: UserPayload | null;
  isAdmin: boolean;
  navigate: Navigate;
  homeSection: string;
  modulesMeta: ModuleStatusPayload[];
}

export default function PageBody({ switchedOff, path, resolved, routeMissing, startup, startWorkspace, me, isAdmin, navigate, homeSection, modulesMeta }: PageBodyProps) {
  const ActiveComponent = resolved?.component;
  if (switchedOff) return <FeatureOff isAdmin={isAdmin} onNavigate={navigate} />;
  if (ActiveComponent) {
    return (
      <ErrorBoundary address={path}>
        <Suspense fallback={<LoadingSkeleton variant="detail" label="Loading workspace section…" />}>
          <ActiveComponent me={me} modulesMeta={modulesMeta} onNavigate={navigate} {...resolved?.props} />
        </Suspense>
      </ErrorBoundary>
    );
  }
  if (routeMissing) {
    return (
      <div className="card">
        <h1>Page not found</h1>
        <p>This page does not exist, the feature is turned off, or your account does not have access to it. If you need it, ask an administrator.</p>
        <button type="button" className="btn primary" onClick={() => navigate(homeSection)}>
          Go to {HOME_NAMES[homeSection] || 'my first page'}
        </button>
      </div>
    );
  }
  if (startup === 'error') {
    return (
      <div className="card">
        <h1>The workspace could not be loaded</h1>
        <LoadError what="The workspace" message="Check your connection and try again." onRetry={startWorkspace} />
      </div>
    );
  }
  if (me && startup === 'ready') {
    return (
      <div className="card">
        <h1>Welcome</h1>
        <p className="muted">You are signed in as a read-only user. No management actions are available for your account.</p>
      </div>
    );
  }
  return <LoadingSkeleton variant="detail" label="Loading workspace…" />;
}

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
import type { Navigate } from '../componentTypes.js';
import type { UserPayload } from '../types.js';
import type { ActiveNavMeta } from '../componentTypes.js';
import Breadcrumb from '../Breadcrumb.jsx';
import OnDemand from '../OnDemand.jsx';
import { isAdministrator } from '../roles.js';

const GettingStartedCard = React.lazy(() => import('../GettingStartedCard.jsx'));

interface PageToplineProps {
  activeNavMeta?: ActiveNavMeta | null;
  activeSection: string;
  navigate: Navigate;
  me?: UserPayload | null;
  cityTitle?: string;
  path: string;
}

export default function PageTopline({ activeNavMeta, activeSection, navigate, me, cityTitle, path }: PageToplineProps) {
  return (
    <div className="page-topline">
      <Breadcrumb
        items={[
          { label: activeNavMeta?.groupLabel || 'Workspace', text: true },
          ...(activeNavMeta?.recordId
            ? [
                { label: activeNavMeta.itemLabel, onClick: () => navigate(activeNavMeta.section!) }, // a record page has its section
                { label: `#${activeNavMeta.recordId}` },
              ]
            : [{ label: activeNavMeta?.itemLabel || '' }]),
        ].filter((it) => it.label)}
      />
      {!activeNavMeta?.recordId && (
        <OnDemand><GettingStartedCard section={activeSection} onNavigate={navigate} me={me} isAdmin={isAdministrator(me)} setupDone={Boolean(cityTitle)} /></OnDemand>
      )}
      {activeSection !== 'help' && (
        // A new tab, so that a half-filled form stays as it is.
        <a
          className="btn sm"
          href={`/app/help?screen=${encodeURIComponent(path || activeSection)}`}
          target="_blank"
          rel="noreferrer"
          title="Help for this screen"
        >
          <span aria-hidden="true">?</span>
          <span className="sr-only">Help for this screen (opens in new tab)</span>
        </a>
      )}
    </div>
  );
}

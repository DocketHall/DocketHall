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
import PermitApprovalsTab from '../tabs/PermitApprovalsTab.jsx';
import PermitDocumentsTab from '../tabs/PermitDocumentsTab.jsx';
import PermitFeesTab from '../tabs/PermitFeesTab.jsx';
import PermitInspectionsTab from '../tabs/PermitInspectionsTab.jsx';
import PermitPlanningTab from '../tabs/PermitPlanningTab.jsx';
import PermitWorkflowTab from '../tabs/PermitWorkflowTab.jsx';
import type { ReactNode } from 'react';
import type { Me, PermitDetail, StaffUser } from '../detailTypes.js';

/** The open tab. The overview only hides, so that its forms keep what was typed in them. */
export default function PermitTabPanel({ tab, permit, me, isManager, inspectionsEnabled, staffUsers, outsideAgencies = [], paymentAsked, onUpdated, children }: {
  tab: string; permit: PermitDetail; me?: Me | null; isManager?: boolean; inspectionsEnabled?: boolean;
  staffUsers?: StaffUser[]; outsideAgencies?: string[]; paymentAsked?: number; onUpdated: (permit: PermitDetail) => void; children?: ReactNode;
}) {
  return (
    <>
      <div hidden={tab !== 'overview'}>{children}</div>

      {tab === 'planning' && <PermitPlanningTab permit={permit} isManager={isManager} onUpdated={onUpdated} />}

      {tab === 'fees' && <PermitFeesTab permit={permit} me={me} isManager={isManager} paymentAsked={paymentAsked} onUpdated={onUpdated} />}

      {tab === 'workflow' && (
        <PermitWorkflowTab
          permit={permit}
          isManager={isManager}
          staffUsers={staffUsers}
          onUpdated={onUpdated}
        />
      )}

      {tab === 'approvals' && <PermitApprovalsTab permit={permit} isManager={isManager} outsideAgencies={outsideAgencies} onUpdated={onUpdated} />}

      {inspectionsEnabled && tab === 'inspections' && <PermitInspectionsTab permit={permit} isManager={isManager} staffUsers={staffUsers} onUpdated={onUpdated} />}

      {tab === 'documents' && <PermitDocumentsTab permit={permit} me={me} isManager={isManager} onUpdated={onUpdated} />}
    </>
  );
}

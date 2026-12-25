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
import { handleTabListKeyDown } from '../../../core/a11y.js';
import type { PermitDetail } from '../detailTypes.js';

export default function PermitTabList({ permit, tab, setTab, isManager, inspectionsEnabled }: {
  permit: PermitDetail; tab: string; setTab: (tab: string) => void; isManager?: boolean; inspectionsEnabled?: boolean;
}) {
  const workflow = permit.workflow_steps || [];
  const inspections = permit.inspections || [];
  const messages = permit.messages || [];
  const docs = permit.documents || [];
  return (
    <div className="tabs" role="tablist" aria-label="Permit detail sections" onKeyDown={handleTabListKeyDown}>
      {[
        ['overview', 'Overview & Review'],
        ['planning', 'Planning & Zoning'],
        ['fees', `Fees & Escrow (${(permit.fee_entries || []).length})`],
        ['workflow', isManager ? `Workflow & Messages (${workflow.length + messages.length})` : `Status & Messages (${messages.length})`],
        ...(inspectionsEnabled ? [['inspections', `Inspections (${inspections.length})`]] : []),
        ['documents', `Documents (${docs.length})`],
      ].map(([k, lbl]) => (
        <button role="tab" aria-selected={tab === k} tabIndex={tab === k ? 0 : -1} key={k} type="button" className={`btn sm${tab === k ? ' active' : ''}`} onClick={() => setTab(k)}>
          {lbl}
        </button>
      ))}
    </div>
  );
}

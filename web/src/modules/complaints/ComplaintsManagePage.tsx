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

import { useRef, useState } from 'react';
import { useToast } from '../../core/toast.jsx';
import { useTab } from '../../core/address.js';
import { useFeature } from '../../core/features.js';
import { useEditAddress } from '../../core/useEditAddress.js';
import { usePageTitle } from '../../core/pageTitle.js';
import { focusElement, useViewFocus } from '../../core/useViewFocus.js';
import AssetsManageTab from './AssetsManageTab.jsx';
import { OralIntakeTab, ReinspectionQueueTab, WorkOrdersTab } from './ComplaintsSecondaryTabs.jsx';
import CaseDetail from './manage/CaseDetail.jsx';
import { ManageHeading, ManageTabs } from './manage/ManageHeader.jsx';
import QueueList from './manage/QueueList.jsx';
import { QueueFilters, QueueStats } from './manage/QueueSummary.jsx';
import WorkOrderDialog from './manage/WorkOrderDialog.jsx';
import { useCaseNavigation } from './manage/useCaseNavigation.js';
import { useCaseRefresh } from './manage/useCaseRefresh.js';
import { useCaseSelection } from './manage/useCaseSelection.js';
import { useManageAccess } from './manage/useManageAccess.js';
import { useManageLists } from './manage/useManageLists.js';
import type { UserPayload } from '../../core/types.js';
import type { WorkOrder } from './types.js';

/** The work order in the dialog. The email about a new request leads to ?edit=order-<id>. */
function useEditedOrder(rows: WorkOrder[]) {
  const [editing, setEditing] = useState<WorkOrder | null>(null);
  useEditAddress('order', { rows, editingId: editing?.id, open: setEditing, close: () => setEditing(null) });
  return [editing && (rows.find((wo) => wo.id === editing.id) ?? editing), setEditing] as const;
}

export default function ComplaintsManagePage({ me }: { me?: UserPayload | null }) {
  const showToast = useToast();
  const { canViewPrivate, canDelete, managesCases, makesOrders, tabs } = useManageAccess(me);
  const [q, setQ] = useState('');
  const [statusFilter, setStatusFilter] = useState('');

  const novOn = useFeature('complaints', 'nov_enforcement');
  const [tab, setTab] = useTab('complaints-manage', tabs);

  const selection = useCaseSelection();
  const { selected, selectedIdRef, applyCase } = selection;
  const detailHeadingRef = useViewFocus(selected?.id);
  const pageHeadingRef = useRef<HTMLHeadingElement | null>(null);
  usePageTitle(tab === 'queue' && selected ? selected.complaint_number
    : ({ reinspection: 'Reinspection and Deadlines', intake: 'Log Complaint', work_orders: 'Work Orders', assets: 'Assets' } as Record<string, string>)[tab] || ''); // other tabs have no title of their own

  const { stats, queue, pg, workOrders, reinspections } = useManageLists({ q, statusFilter, tab, managesCases });
  const woList: WorkOrder[] = workOrders.items;
  const setWoList = workOrders.change;
  const [editingWo, setEditingWo] = useEditedOrder(woList);

  useCaseRefresh({ queue, applyCase, selectedIdRef });
  const { openCase, closeCase, showCreated, leaveDeleted, opened } = useCaseNavigation({ selection, queue });

  const showOrders = () => {
    setTab('work_orders');
    // The pressed button leaves with the case panel.
    setTimeout(() => focusElement(pageHeadingRef.current), 0);
  };

  return (
    <div className="stack-lg">
      <ManageHeading tab={tab} novOn={novOn} headingRef={pageHeadingRef} />

      {tab !== 'work_orders' && tab !== 'assets' && (
        <ManageTabs tab={tab} setTab={setTab} count={queue.items.length} />
      )}

      {tab === 'work_orders' && (
        <WorkOrdersTab list={workOrders} woList={woList} setWoList={setWoList} setEditingWo={setEditingWo} canDelete={canDelete} showToast={showToast} />
      )}
      {tab === 'assets' && (
        <AssetsManageTab canDelete={canDelete} />
      )}
      {tab === 'reinspection' && (
        <ReinspectionQueueTab list={reinspections} onOpen={openCase} />
      )}
      {tab === 'intake' && (
        <OralIntakeTab showToast={showToast} onCreated={showCreated} />
      )}

      {tab === 'queue' && (
        <>
          <QueueStats stats={stats} opened={opened} />

          <QueueFilters q={q} setQ={setQ} statusFilter={statusFilter} setStatusFilter={setStatusFilter} />

          <div className={`split-detail-layout${selected ? '' : ' single'}`}>
            <QueueList queue={queue} pg={pg} selected={selected} openCase={(c) => openCase(c.id)} />

            {selected && (
              <CaseDetail
                key={selected.id}
                selected={selected}
                applyCase={applyCase}
                me={me}
                novOn={novOn}
                workOrdersOn={makesOrders}
                canDelete={canDelete}
                canViewPrivate={canViewPrivate}
                headingRef={detailHeadingRef}
                onClose={closeCase}
                onDeleted={leaveDeleted}
                onOrderMade={showOrders}
                // The notice form, with the pressed button, has just closed.
                onNoticeIssued={() => setTimeout(() => focusElement(detailHeadingRef.current), 0)}
              />
            )}
          </div>
        </>
      )}

      {editingWo && <WorkOrderDialog order={editingWo} setWoList={setWoList} onClose={() => setEditingWo(null)} />}
    </div>
  );
}

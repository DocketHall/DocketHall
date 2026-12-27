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
import { pushAppUrl, useUrlTab } from '../../core/useUrlTab.js';
import { useFeature } from '../../core/features.js';
import { useEditAddress } from '../../core/useEditAddress.js';
import { usePageTitle } from '../../core/pageTitle.js';
import { editedFields } from '../../core/recordForm.js';
import { guardNavigation, useUnsavedChanges } from '../../core/unsavedChanges.js';
import { useViewFocus } from '../../core/useViewFocus.js';
import AssetsManageTab from './AssetsManageTab.jsx';
import { OralIntakeTab, ReinspectionQueueTab, WorkOrdersTab } from './ComplaintsSecondaryTabs.jsx';
import CaseDetail from './manage/CaseDetail.jsx';
import { ManageHeading, ManageTabs } from './manage/ManageHeader.jsx';
import { orderToEdit } from './manage/caseForms.js';
import QueueList from './manage/QueueList.jsx';
import { QueueFilters, QueueStats } from './manage/QueueSummary.jsx';
import WorkOrderDialog from './manage/WorkOrderDialog.jsx';
import { useCaseActions } from './manage/useCaseActions.js';
import { useCaseDrafts } from './manage/useCaseDrafts.js';
import { useCaseEntryActions } from './manage/useCaseEntryActions.js';
import { useCaseNavigation } from './manage/useCaseNavigation.js';
import { useCaseRefresh } from './manage/useCaseRefresh.js';
import { useCaseSelection } from './manage/useCaseSelection.js';
import { useCodeSections } from './manage/useCodeSections.js';
import { useDocumentActions } from './manage/useDocumentActions.js';
import { useManageAccess } from './manage/useManageAccess.js';
import { useManageLists } from './manage/useManageLists.js';
import { useOralIntake } from './manage/useOralIntake.js';
import type { UserPayload } from '../../core/types.js';
import type { EditingWorkOrder } from './manage/WorkOrderDialog.jsx';
import type { Complaint, WorkOrder } from './types.js';

/** The work order in the dialog. The email about a new request leads to ?edit=order-<id>. */
function useEditedOrder(rows: WorkOrder[]) {
  const [editing, setEditing] = useState<EditingWorkOrder | null>(null);
  useEditAddress('order', {
    rows, editingId: editing?.id, open: (wo) => setEditing(orderToEdit(wo)), close: () => setEditing(null),
  });
  return [editing, setEditing] as const;
}

export default function ComplaintsManagePage({ me, initialId = null, initialTab = '' }: { me?: UserPayload | null; initialId?: number | null; initialTab?: string }) {
  const showToast = useToast();
  const { canViewPrivate, canDelete, managesCases, makesOrders, tabs, firstTab } = useManageAccess(me);
  const [q, setQ] = useState('');
  const [statusFilter, setStatusFilter] = useState('');

  const novOn = useFeature('complaints', 'nov_enforcement');
  const [tab, setTab] = useUrlTab('complaints-manage', tabs, firstTab, initialTab);

  const selection = useCaseSelection();
  const { selected, editForm, selectedIdRef, applyCase } = selection;
  const drafts = useCaseDrafts(me);
  const { errors, setError, resetCaseDrafts } = drafts;
  const { edit, setEdit } = selection;
  // The open case and its drafts stay in the page while another tab is shown.
  useUnsavedChanges(Boolean(edit) && (Object.keys(editedFields(edit!.base, edit!.form)).length > 0 || drafts.hasDrafts), {
    discard: () => {
      setEdit((prev) => prev && { ...prev, form: prev.base });
      resetCaseDrafts();
    },
  });
  const [savingWo, setSavingWo] = useState(false);
  const detailHeadingRef = useViewFocus(selected?.id);
  const pageHeadingRef = useRef<HTMLHeadingElement | null>(null);
  usePageTitle(tab === 'queue' && selected ? selected.complaint_number
    : ({ reinspection: 'Reinspection and Deadlines', intake: 'Log Complaint', work_orders: 'Work Orders', assets: 'Assets' } as Record<string, string>)[tab] || ''); // other tabs have no title of their own

  const { stats, queue, pg, workOrders, reinspections } = useManageLists({ q, statusFilter, tab, managesCases });
  const loadAll = queue.reload;
  const items: Complaint[] = queue.items;
  const woList: WorkOrder[] = workOrders.items;
  const setWoList = workOrders.setItems;
  const [editingWo, setEditingWo] = useEditedOrder(woList);

  useCaseRefresh({ items, applyCase, loadAll, selectedIdRef });
  const { codeSections, codeSectionsFailed } = useCodeSections();

  const { openCase, closeCase, openById, missing } = useCaseNavigation({
    selection, resetCaseDrafts, tab, setTab, queue, initialId, showToast, pushAppUrl,
  });
  const oral = useOralIntake({ openCase, loadAll, setError, showToast });
  const caseActions = useCaseActions({
    me, selection, drafts, closeCase, loadAll, setTab, showToast, detailHeadingRef, pageHeadingRef,
  });
  const documentActions = useDocumentActions({ selection, drafts, loadAll, showToast });
  const entryActions = useCaseEntryActions({ me, selection, drafts, loadAll, showToast });

  return (
    <div className="stack-lg">
      <ManageHeading tab={tab} novOn={novOn} headingRef={pageHeadingRef} />

      {tab !== 'work_orders' && tab !== 'assets' && (
        <ManageTabs tab={tab} setTab={setTab} count={items.length} />
      )}

      {tab === 'work_orders' && (
        <WorkOrdersTab list={workOrders} woList={woList} setWoList={setWoList} setEditingWo={setEditingWo} canDelete={canDelete} showToast={showToast} />
      )}
      {tab === 'assets' && (
        <AssetsManageTab canDelete={canDelete} />
      )}
      {tab === 'reinspection' && (
        <ReinspectionQueueTab list={reinspections} onOpen={(id) => guardNavigation(() => openById(id))} />
      )}
      {tab === 'intake' && (
        <OralIntakeTab oralForm={oral.oralForm} setOralForm={oral.setOralForm} handleLogOral={oral.handleLogOral} saving={oral.savingOral} error={errors.oral} />
      )}

      {tab === 'queue' && (
        <>
          <QueueStats stats={stats} missing={missing} />

          <QueueFilters q={q} setQ={setQ} statusFilter={statusFilter} setStatusFilter={setStatusFilter} />

          <div className={`split-detail-layout${selected ? '' : ' single'}`}>
            <QueueList queue={queue} pg={pg} selected={selected} openCase={(c) => { if (c.id !== selected?.id) guardNavigation(() => openCase(c)); }} />

            {selected && editForm && (
              <CaseDetail
                selection={selection}
                drafts={drafts}
                caseActions={caseActions}
                documentActions={documentActions}
                entryActions={entryActions}
                codeSections={codeSections}
                codeSectionsFailed={codeSectionsFailed}
                novOn={novOn}
                workOrdersOn={makesOrders}
                canDelete={canDelete}
                canViewPrivate={canViewPrivate}
                headingRef={detailHeadingRef}
                onClose={() => guardNavigation(() => closeCase())}
              />
            )}
          </div>
        </>
      )}

      {editingWo && (
        <WorkOrderDialog
          editingWo={editingWo}
          setEditingWo={setEditingWo}
          savingWo={savingWo}
          setSavingWo={setSavingWo}
          woList={woList}
          setWoList={setWoList}
          error={errors.wo}
          setError={setError}
          showToast={showToast}
        />
      )}
    </div>
  );
}

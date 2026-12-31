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

import { useMemo, useEffect, useState } from 'react';
import { useFeature } from '../../core/features.js';
import { api, hasPermission } from '../../core/api.js';
import { refresh } from '../../core/loaded.js';
import ModuleNotificationsCard from '../../core/ModuleNotificationsCard.jsx';
import { useToast } from '../../core/toast.jsx';
import { useOpenRecord, useTab } from '../../core/address.js';
import { useEditAddress } from '../../core/useEditAddress.js';
import { usePageTitle } from '../../core/pageTitle.js';
import { editedFields } from '../../core/recordForm.js';
import { useUnsavedChanges } from '../../core/unsavedChanges.js';
import FoiaRequestsTab from './FoiaRequestsTab.jsx';
import FoiaEditDialog from './FoiaEditDialog.jsx';
import NewRecordForm from './NewRecordForm.jsx';
import RecordsHeader from './RecordsHeader.jsx';
import RepositoryTab from './RepositoryTab.jsx';
import { useDetailFromUrl } from '../../core/useDetailFromUrl.js';
import { useKeepFocus } from '../../core/useKeepFocus.js';
import { useRecordActions } from './useRecordActions.js';
import { useRecordLists } from './useRecordLists.js';
import { useSelectedRecord } from './useSelectedRecord.js';
import {
  EMPTY_FORM, RECORDS_NOTIFICATION_EVENTS, RECORDS_TABS, recordToForm, renewalDays, requestToEdit, CategoriesContext,
} from './recordFields.js';
import type { FormEvent } from 'react';
import type { UserPayload } from '../../core/types.js';
import type { EditingFoia, RepositoryRecord } from './types.js';
import OpenProblem from '../../core/OpenProblem.jsx';
import type { StaffRecordOut } from '../../core/apiTypes/index.js';

export default function RecordsPage({ me }: { me?: UserPayload | null; initialTab?: string }) {
  const keepRef = useKeepFocus();
  const showToast = useToast();
  const canManage = hasPermission(me, 'records.manage');

  const [createError, setCreateError] = useState<unknown>(null);

  const foiaOn = useFeature('records', 'foia_requests');
  // A request names who asked, so it is only for staff who answer it.
  const foiaShown = foiaOn && canManage;
  const tabs = useMemo(() => RECORDS_TABS.filter((t) => t !== 'foia' || foiaShown), [foiaShown]);
  const [tab, setTab] = useTab('records-repo', tabs);
  const [openId, openRecord] = useOpenRecord('records-repo');
  const [newForm, setNewForm] = useState({ ...EMPTY_FORM });
  const [savingNew, setSavingNew] = useState(false);

  const record = useSelectedRecord();
  const { selected, setSelected, edit, setEdit, selectedIdRef, applyRecord } = record;
  useUnsavedChanges(Boolean(edit) && Object.keys(editedFields(edit!.base, edit!.form)).length > 0, {
    discard: () => setEdit((prev) => prev && { ...prev, form: prev.base }),
  });
  const [editingFoia, setEditingFoia] = useState<EditingFoia | null>(null);
  const [savingFoia, setSavingFoia] = useState(false);

  const lists = useRecordLists(tab);
  const { list, foiaList } = lists;
  const { current } = list;
  const items: RepositoryRecord[] = list.items;
  // The email about a new request leads to ?edit=request-<id>.
  useEditAddress('request', {
    rows: foiaList.items, editingId: editingFoia?.id,
    open: (fr) => setEditingFoia(requestToEdit(fr)), close: () => setEditingFoia(null),
  });

  // A list from an earlier visit or search may be older than the open record, and would undo what was just saved.
  useEffect(() => {
    const fresh = current && items.find((x) => x.id === selectedIdRef.current);
    if (fresh) applyRecord(fresh);
  }, [items, current, applyRecord, selectedIdRef]);

  function show(rec: RepositoryRecord | null) {
    if (rec && selectedIdRef.current === rec.id) return;
    selectedIdRef.current = rec?.id ?? null;
    setSelected(rec);
    const form = rec && recordToForm(rec);
    setEdit(form && { base: form, form });
  }

  const opened = useDetailFromUrl({
    id: openId,
    selectedId: selected?.id,
    items,
    ready: list.loaded || Boolean(list.error),
    onOpen: show,
    onClose: () => show(null),
    fetchOne: (id: number) => api<StaffRecordOut>(`/api/records/${id}`),
  });

  async function handleCreate(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setCreateError(null);
    if (!newForm.title.trim()) {
      setCreateError({ message: 'Title is required', detail: [{ loc: ['title'], msg: 'Title is required' }] });
      return;
    }
    setSavingNew(true);
    try {
      const created = await api<StaffRecordOut>('/api/records', {
        method: 'POST',
        body: JSON.stringify({
          ...newForm,
          renewal_notice_days: renewalDays(newForm.renewal_notice_days),
        }),
      });
      showToast('Record created', 'ok');
      setNewForm({ ...EMPTY_FORM });
      show(created);
      openRecord(created.id, { saved: true });
      await refresh('/api/records');
    } catch (err) {
      setCreateError(err);
    } finally {
      setSavingNew(false);
    }
  }

  const actions = useRecordActions({ record, closeDetail: () => openRecord(null, { saved: true }), showToast });

  usePageTitle(selected ? selected.title : ({ repository: 'Repository', foia: 'FOIA Requests', add: 'New Record', notifications: 'Notifications' } as Record<string, string>)[tab]);

  return (
    <CategoriesContext.Provider value={lists.categories}>
    <div ref={keepRef} className="stack-lg">
      <RecordsHeader tab={tab} setTab={setTab} foiaOn={foiaShown} canManage={canManage} items={items} hasMore={list.hasMore} />

      <OpenProblem opened={opened} what="record" />
      {tab === 'foia' && (
        <FoiaRequestsTab list={foiaList} canManage={canManage} setEditingFoia={setEditingFoia} showToast={showToast} />
      )}

      {tab === 'add' && canManage && (
        <NewRecordForm
          newForm={newForm}
          setNewForm={setNewForm}
          onSubmit={handleCreate}
          createError={createError}
          savingNew={savingNew}
          onCancel={() => setTab('repository')}
        />
      )}

      {tab === 'repository' && (
        <RepositoryTab
          me={me}
          lists={lists}
          record={record}
          actions={actions}
          canManage={canManage}
          openDetail={(rec) => openRecord(rec.id)}
          closeDetail={() => openRecord(null)}
        />
      )}

      {tab === 'notifications' && canManage && (
        <ModuleNotificationsCard
          moduleId="records"
          title={foiaOn ? 'Records & FOIA Email Notifications' : 'Records Email Notifications'}
          events={RECORDS_NOTIFICATION_EVENTS.filter((e) => foiaOn || e.key !== 'records_foia')}
        />
      )}

      {editingFoia && (
        <FoiaEditDialog
          editingFoia={editingFoia}
          setEditingFoia={setEditingFoia}
          savingFoia={savingFoia}
          setSavingFoia={setSavingFoia}
          changeRequests={foiaList.change}
          showToast={showToast}
        />
      )}
    </div>
    </CategoriesContext.Provider>
  );
}

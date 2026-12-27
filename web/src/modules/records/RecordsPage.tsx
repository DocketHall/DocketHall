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
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { api, hasPermission } from '../../core/api.js';
import ModuleNotificationsCard from '../../core/ModuleNotificationsCard.jsx';
import { useToast } from '../../core/toast.jsx';
import { pushAppUrl, useUrlTab } from '../../core/useUrlTab.js';
import { useEditAddress } from '../../core/useEditAddress.js';
import { usePageTitle } from '../../core/pageTitle.js';
import { editedFields } from '../../core/recordForm.js';
import { guardNavigation, useUnsavedChanges } from '../../core/unsavedChanges.js';
import FoiaRequestsTab from './FoiaRequestsTab.jsx';
import FoiaEditDialog from './FoiaEditDialog.jsx';
import NewRecordForm from './NewRecordForm.jsx';
import RecordsHeader from './RecordsHeader.jsx';
import RepositoryTab from './RepositoryTab.jsx';
import { useDetailFromUrl } from '../../core/useDetailFromUrl.js';
import { usePdfUpload } from '../../core/usePdfUpload.js';
import { useKeepFocus } from '../../core/useKeepFocus.js';
import { useRecordActions } from './useRecordActions.js';
import { useRecordLists } from './useRecordLists.js';
import { useSelectedRecord } from './useSelectedRecord.js';
import {
  EMPTY_FORM, PUBLISH_WITHOUT_FILE, RECORDS_NOTIFICATION_EVENTS, RECORDS_TABS, recordToForm, renewalDays, requestToEdit, CategoriesContext,
} from './recordFields.js';
import type { FormEvent } from 'react';
import type { UserPayload } from '../../core/types.js';
import type { EditingFoia, FoiaRequest, RepositoryRecord, Thrown } from './types.js';

export default function RecordsPage({ me, initialTab = '', initialId = null }: { me?: UserPayload | null; initialTab?: string; initialId?: number | null }) {
  const keepRef = useKeepFocus();
  const showToast = useToast();
  const canManage = hasPermission(me, 'records.manage');

  const [createError, setCreateError] = useState<unknown>(null);

  const foiaOn = useFeature('records', 'foia_requests');
  // A request names who asked, so it is only for staff who answer it.
  const foiaShown = foiaOn && canManage;
  const tabs = useMemo(() => RECORDS_TABS.filter((t) => t !== 'foia' || foiaShown), [foiaShown]);
  const [tab, setTab] = useUrlTab('records-repo', tabs, 'repository', initialTab);
  const [newForm, setNewForm] = useState({ ...EMPTY_FORM });
  const [savingNew, setSavingNew] = useState(false);

  const record = useSelectedRecord();
  const { selected, setSelected, edit, setEdit, selectedIdRef, applyRecord } = record;
  useUnsavedChanges(Boolean(edit) && Object.keys(editedFields(edit!.base, edit!.form)).length > 0, {
    discard: () => setEdit((prev) => prev && { ...prev, form: prev.base }),
  });
  const { uploadFile, overrideDialog } = usePdfUpload(me);
  const [editingFoia, setEditingFoia] = useState<EditingFoia | null>(null);
  const [savingFoia, setSavingFoia] = useState(false);

  const lists = useRecordLists(tab);
  const { list, foiaList, loadFoia } = lists;
  const loadRecords = list.reload;
  const items: RepositoryRecord[] = list.items;
  const foiaItems: FoiaRequest[] = lists.foiaItems;
  const setFoiaItems = lists.setFoiaItems;
  // The email about a new request leads to ?edit=request-<id>.
  useEditAddress('request', {
    rows: foiaItems, editingId: editingFoia?.id,
    open: (fr) => setEditingFoia(requestToEdit(fr)), close: () => setEditingFoia(null),
  });

  useEffect(() => {
    const fresh = items.find((x) => x.id === selectedIdRef.current);
    if (fresh) applyRecord(fresh);
  }, [items, applyRecord, selectedIdRef]);

  useEffect(() => {
    const onAiAction = () => {
      loadRecords();
      if (tab === 'foia') loadFoia();
    };
    window.addEventListener('dockethall:ai-action', onAiAction);
    return () => window.removeEventListener('dockethall:ai-action', onAiAction);
  }, [loadRecords, loadFoia, tab]);

  function openDetail(rec: RepositoryRecord, pushUrl = true) {
    if (selectedIdRef.current !== rec.id) {
      selectedIdRef.current = rec.id;
      setSelected(rec);
      const form = recordToForm(rec);
      setEdit({ base: form, form });
    }
    if (tab !== 'repository') setTab('repository', { skipUrl: true });
    const target = `/app/records-repo/${rec.id}`;
    if (pushUrl && location.pathname !== target) pushAppUrl(target);
  }

  function closeDetail(pushUrl = true) {
    selectedIdRef.current = null;
    setSelected(null);
    setEdit(null);
    if (pushUrl && location.pathname !== '/app/records-repo') pushAppUrl('/app/records-repo');
  }

  useDetailFromUrl({
    initialId,
    selectedId: selected?.id,
    items,
    ready: list.loaded || Boolean(list.error),
    onOpen: (rec: RepositoryRecord) => openDetail(rec, false),
    onClose: () => closeDetail(false),
    fetchOne: (id: number) => api<RepositoryRecord>(`/api/records/${id}`),
    onError: (err: Thrown) => showToast(err.message || 'That record could not be opened', 'error'),
  });

  async function handleCreate(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setCreateError(null);
    if (!newForm.title.trim()) {
      setCreateError({ message: 'Title is required', detail: [{ loc: ['title'], msg: 'Title is required' }] });
      return;
    }
    // A new record has no file yet: they are added once it is saved.
    if (newForm.is_public && !(await confirmAction(PUBLISH_WITHOUT_FILE))) return;
    setSavingNew(true);
    try {
      const created = await api<RepositoryRecord>('/api/records', {
        method: 'POST',
        body: JSON.stringify({
          ...newForm,
          renewal_notice_days: renewalDays(newForm.renewal_notice_days),
        }),
      });
      showToast('Record created', 'ok');
      setNewForm({ ...EMPTY_FORM });
      openDetail(created);
      await loadRecords();
    } catch (err) {
      setCreateError(err);
    } finally {
      setSavingNew(false);
    }
  }

  const actions = useRecordActions({ record, loadRecords, closeDetail, uploadFile, showToast });

  usePageTitle(selected ? selected.title : ({ repository: 'Repository', foia: 'FOIA Requests', add: 'New Record', notifications: 'Notifications' } as Record<string, string>)[tab]);

  return (
    <CategoriesContext.Provider value={lists.categories}>
    <div ref={keepRef} className="stack-lg">
      <RecordsHeader tab={tab} setTab={setTab} foiaOn={foiaShown} canManage={canManage} items={items} hasMore={list.hasMore} />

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
          openDetail={(rec) => { if (rec.id !== selected?.id) guardNavigation(() => openDetail(rec)); }}
          closeDetail={() => guardNavigation(() => closeDetail())}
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
          foiaItems={foiaItems}
          setFoiaItems={setFoiaItems}
          showToast={showToast}
        />
      )}
      {overrideDialog}
    </div>
    </CategoriesContext.Provider>
  );
}

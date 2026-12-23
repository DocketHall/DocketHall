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

import { useMemo, useCallback, useEffect, useRef, useState } from 'react';
import { useFeature } from '../../core/features.js';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import ModalHeader from '../../core/ModalHeader.jsx';
import DataTable from '../../core/DataTable.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import StatusBadge from '../../core/StatusBadge.jsx';
import { handleTabListKeyDown } from '../../core/a11y.js';
import ModalDialog from '../../core/ModalDialog.jsx';
import { api, formatDate, formatSize, hasPermission, formatDateOnly } from '../../core/api.js';
import ModuleNotificationsCard from '../../core/ModuleNotificationsCard.jsx';
import PdfComplianceButton from '../../core/PdfComplianceButton.jsx';
import { useToast } from '../../core/toast.jsx';
import { pushAppUrl, useUrlTab } from '../../core/useUrlTab.js';
import Pagination, { usePagination } from '../../core/Pagination.jsx';

import FoiaRequestsTab from './FoiaRequestsTab.jsx';
import { editedFields, rebaseEdit } from '../../core/recordForm.js';
import LoadError from '../../core/LoadError.jsx';
import { LoadMore } from './shared/ListStatus.jsx';
import { useDetailFromUrl } from './shared/useDetailFromUrl.js';
import { usePagedList } from './shared/usePagedList.js';
import { warnPdf } from '../../core/warnPdf.js';
import { usePdfUpload } from './shared/usePdfUpload.js';
import BusyButton from '../../core/BusyButton.jsx';
import { useKeepFocus } from './shared/useKeepFocus.js';
import FormError from '../../core/FormError.jsx';
import { usePageTitle } from '../../core/pageTitle.js';
import { useViewFocus } from '../../core/useViewFocus.js';

const PAGE_SIZE = 200;

const RECORDS_TABS = ['repository', 'foia', 'add', 'notifications'];

const RECORDS_NOTIFICATION_EVENTS = [
  {
    key: 'records_foia',
    label: 'New FOIA / Public Records Request',
    description: 'Sent to configured staff recipients when a resident submits a public records request online.',
  },
];

const CATEGORIES = [
  'Contract',
  'Resolution',
  'Ordinance',
  'Agreement',
  'Easement',
  'Policy',
  'Other',
];

const STATUSES = ['active', 'pending', 'expired', 'archived', 'superseded'];

const EMPTY_FORM = {
  doc_number: '',
  category: 'Contract',
  title: '',
  counterparty: '',
  effective_date: '',
  expiration_date: '',
  renewal_notice_days: 30,
  status: 'active',
  tags: '',
  notes: '',
  is_public: false,
  auto_unpublish_on_expire: false,
};

const recordToForm = (rec) => ({
  doc_number: rec.doc_number || '',
  category: rec.category || 'Contract',
  title: rec.title || '',
  counterparty: rec.counterparty || '',
  effective_date: rec.effective_date || '',
  expiration_date: rec.expiration_date || '',
  renewal_notice_days: rec.renewal_notice_days ?? 30,
  status: rec.status || 'active',
  tags: rec.tags || '',
  notes: rec.notes || '',
  is_public: Boolean(rec.is_public),
  auto_unpublish_on_expire: Boolean(rec.auto_unpublish_on_expire),
});

const renewalDays = (value) => (value === '' ? 30 : Number(value));

function ExpiryBadge({ flag }) {
  if (flag === 'expired') {
    return (
      <span
        className="badge"
        style={{ background: 'var(--cd-red-100)', color: 'var(--cd-red-800)', marginLeft: 6 }}
      >
        Expired
      </span>
    );
  }
  if (flag === 'expiring_soon') {
    return (
      <span
        className="badge"
        style={{ background: 'var(--cd-amber-100)', color: 'var(--cd-amber-800)', marginLeft: 6 }}
      >
        Expiring Soon
      </span>
    );
  }
  return null;
}

export default function RecordsPage({ me, initialTab = '', initialId = null }) {
  const keepRef = useKeepFocus();
  const showToast = useToast();
  const canManage = hasPermission(me, 'records.manage');

  const [editError, setEditError] = useState(null);
  const [createError, setCreateError] = useState(null);
  const [expiringCount, setExpiringCount] = useState(0);

  const [q, setQ] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [expiringOnly, setExpiringOnly] = useState(false);

  const foiaOn = useFeature('records', 'foia_requests');
  const tabs = useMemo(() => RECORDS_TABS.filter((t) => t !== 'foia' || foiaOn), [foiaOn]);
  const [tab, setTab] = useUrlTab('records-repo', tabs, 'repository', initialTab);
  const [newForm, setNewForm] = useState({ ...EMPTY_FORM });
  const [savingNew, setSavingNew] = useState(false);

  const [selected, setSelected] = useState(null);
  const recordHeadingRef = useViewFocus(selected?.id);
  useEffect(() => { setEditError(null); }, [selected?.id]);
  // The open record's form plus the values it was opened with, so a save sends only edits.
  const [edit, setEdit] = useState(null);
  const editForm = edit?.form;
  const setEditForm = (form) => setEdit((prev) => ({ ...prev, form }));
  const selectedIdRef = useRef(null);
  const { uploadFile, overrideDialog } = usePdfUpload(me);
  const [savingEdit, setSavingEdit] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const [editingFoia, setEditingFoia] = useState(null);
  const [savingFoia, setSavingFoia] = useState(false);

  const loadPage = useCallback(async (offset) => {
    const params = new URLSearchParams();
    if (q.trim()) params.set('q', q.trim());
    if (categoryFilter) params.set('category', categoryFilter);
    if (statusFilter) params.set('status', statusFilter);
    if (expiringOnly) params.set('expiring_only', 'true');
    if (offset) params.set('offset', String(offset));
    const qs = params.toString();
    const data = await api(`/api/records${qs ? `?${qs}` : ''}`);
    setExpiringCount(data.expiring_count || 0);
    return data.items || [];
  }, [q, categoryFilter, statusFilter, expiringOnly]);
  const list = usePagedList(loadPage, { pageSize: PAGE_SIZE, delay: q ? 150 : 0 });
  const { items, reload: loadRecords } = list;
  const pg = usePagination(items, 25);

  const loadFoiaPage = useCallback(async (offset) => {
    const rows = await api(`/api/records/requests${offset ? `?offset=${offset}` : ''}`);
    return Array.isArray(rows) ? rows : [];
  }, []);
  const foiaList = usePagedList(loadFoiaPage, { pageSize: PAGE_SIZE, enabled: tab === 'foia' });
  const { items: foiaItems, setItems: setFoiaItems, reload: loadFoia } = foiaList;

  /** Show newer server data for the open record without losing unsaved edits. */
  const applyRecord = useCallback((updated, sent = {}) => {
    if (!updated?.id || selectedIdRef.current !== updated.id) return;
    setSelected(updated);
    setEdit((prev) => (prev
      ? rebaseEdit({ base: { ...prev.base, ...sent }, form: prev.form }, recordToForm(updated))
      : prev));
  }, []);

  useEffect(() => {
    const fresh = items.find((x) => x.id === selectedIdRef.current);
    if (fresh) applyRecord(fresh);
  }, [items, applyRecord]);

  useEffect(() => {
    const onAiAction = () => {
      loadRecords();
      if (tab === 'foia') loadFoia();
    };
    window.addEventListener('dockethall:ai-action', onAiAction);
    return () => window.removeEventListener('dockethall:ai-action', onAiAction);
  }, [loadRecords, loadFoia, tab]);

  function openDetail(rec, pushUrl = true) {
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
    onOpen: (rec) => openDetail(rec, false),
    onClose: () => closeDetail(false),
    fetchOne: (id) => api(`/api/records/${id}`),
    onError: (err) => showToast(err.message || 'That record could not be opened', 'error'),
  });

  async function handleCreate(e) {
    e.preventDefault();
    setCreateError(null);
    if (!newForm.title.trim()) {
      setCreateError({ message: 'Title is required', detail: [{ loc: ['title'], msg: 'Title is required' }] });
      return;
    }
    setSavingNew(true);
    try {
      const created = await api('/api/records', {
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

  async function handleSaveEdit(e) {
    e.preventDefault();
    setEditError(null);
    if (!selected || !edit) return;
    const changes = editedFields(edit.base, edit.form);
    if (!Object.keys(changes).length) {
      showToast('No changes to save', 'ok');
      return;
    }
    setSavingEdit(true);
    try {
      const updated = await api(`/api/records/${selected.id}`, {
        method: 'PATCH',
        body: JSON.stringify(
          'renewal_notice_days' in changes
            ? { ...changes, renewal_notice_days: renewalDays(changes.renewal_notice_days) }
            : changes,
        ),
      });
      showToast('Record updated', 'ok');
      applyRecord(updated, changes);
      await loadRecords();
    } catch (err) {
      setEditError(err);
    } finally {
      setSavingEdit(false);
    }
  }

  async function handleDeleteRecord(rec) {
    if (!(await confirmAction(`Delete "${rec.title}" and all attached files?`))) return;
    try {
      await api(`/api/records/${rec.id}`, { method: 'DELETE' });
      showToast('Record deleted', 'ok');
      if (selectedIdRef.current === rec.id) closeDetail();
      await loadRecords();
    } catch (err) {
      showToast(err.message || 'Failed to delete record', 'error');
    }
  }

  async function uploadFiles(fileList) {
    if (!selected || !fileList || fileList.length === 0) return;
    setUploading(true);
    try {
      for (const file of Array.from(fileList)) {
        await warnPdf(file, showToast);
        applyRecord(await uploadFile(`/api/records/${selected.id}/files`, file, { title: file.name }));
      }
      showToast('File(s) uploaded', 'ok');
      await loadRecords();
    } catch (err) {
      showToast(err.message || 'Failed to upload file', 'error');
    } finally {
      setUploading(false);
    }
  }

  async function handleDeleteFile(fileId) {
    if (!selected) return;
    if (!(await confirmAction('Remove this attached file?'))) return;
    try {
      const updated = await api(`/api/records/${selected.id}/files/${fileId}`, {
        method: 'DELETE',
      });
      applyRecord(updated);
      showToast('File removed', 'ok');
      await loadRecords();
    } catch (err) {
      showToast(err.message || 'Failed to remove file', 'error');
    }
  }

  usePageTitle(selected ? selected.title : { repository: 'Repository', foia: 'FOIA Requests', add: 'New Record', notifications: 'Notifications' }[tab]);

  return (
    <div ref={keepRef} style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <div>
        <h1 style={{ margin: 0 }}>{tab === 'foia' ? 'FOIA / Public Records' : 'Contracts & Resolutions'}</h1>
        <p className="muted" style={{ margin: '4px 0 0' }}>
          {tab === 'foia'
            ? 'Track public records requests from intake to response.'
            : 'Central archive for city contracts, resolutions, ordinances, agreements, and renewal tracking.'}
        </p>
      </div>

      <div className="tabs" role="tablist" aria-label="Public records sections" onKeyDown={handleTabListKeyDown}>
        <button role="tab" aria-selected={tab === 'repository'} tabIndex={tab === 'repository' ? 0 : -1} type="button" className={`btn sm${tab === 'repository' ? ' active' : ''}`} onClick={() => setTab('repository')}>
          Document Repository ({items.length}{list.hasMore ? '+' : ''})
        </button>
        {foiaOn && (
          <button role="tab" aria-selected={tab === 'foia'} tabIndex={tab === 'foia' ? 0 : -1} type="button" className={`btn sm${tab === 'foia' ? ' active' : ''}`} onClick={() => setTab('foia')}>
            FOIA / Data Requests
          </button>
        )}
        {canManage && (
          <button role="tab" aria-selected={tab === 'add'} tabIndex={tab === 'add' ? 0 : -1} type="button" className={`btn sm${tab === 'add' ? ' active' : ''}`} onClick={() => setTab('add')}>
            + Add Record
          </button>
        )}
        {canManage && (
          <button role="tab" aria-selected={tab === 'notifications'} tabIndex={tab === 'notifications' ? 0 : -1} type="button" className={`btn sm${tab === 'notifications' ? ' active' : ''}`} onClick={() => setTab('notifications')}>
            Email Notifications
          </button>
        )}
      </div>

      {tab === 'foia' && (
        <FoiaRequestsTab list={foiaList} canManage={canManage} setEditingFoia={setEditingFoia} showToast={showToast} />
      )}

      {tab === 'add' && canManage && (
        <form className="card" onSubmit={handleCreate} style={{ display: 'grid', gap: 12 }}>
          <FormError error={createError} />
          <h2 style={{ margin: 0 }}>New Repository Record</h2>
          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
              gap: 12,
            }}
          >
            <label>
              <div className="muted" style={{ fontSize: 12 }}>Document #</div>
              <input
                className="input"
                name="doc_number"
                value={newForm.doc_number}
                onChange={(e) => setNewForm({ ...newForm, doc_number: e.target.value })}
                placeholder="e.g. RES-2026-014"
              />
            </label>
            <label>
              <div className="muted" style={{ fontSize: 12 }}>Category</div>
              <select
                className="input"
                name="category"
                value={newForm.category}
                onChange={(e) => setNewForm({ ...newForm, category: e.target.value })}
              >
                {CATEGORIES.map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
            </label>
            <label>
              <div className="muted" style={{ fontSize: 12 }}>Status</div>
              <select
                className="input"
                name="status"
                value={newForm.status}
                onChange={(e) => setNewForm({ ...newForm, status: e.target.value })}
              >
                {STATUSES.map((s) => (
                  <option key={s} value={s}>{s}</option>
                ))}
              </select>
            </label>
            <label>
              <div className="muted" style={{ fontSize: 12 }}>Title (required)</div>
              <input
                className="input"
                required
                name="title"
                value={newForm.title}
                onChange={(e) => setNewForm({ ...newForm, title: e.target.value })}
                placeholder="Document title"
              />
            </label>
            <label>
              <div className="muted" style={{ fontSize: 12 }}>Counterparty / Vendor</div>
              <input
                className="input"
                name="counterparty"
                value={newForm.counterparty}
                onChange={(e) => setNewForm({ ...newForm, counterparty: e.target.value })}
                placeholder="Vendor or organization"
              />
            </label>
            <label>
              <div className="muted" style={{ fontSize: 12 }}>Effective Date</div>
              <input
                type="date"
                className="input"
                name="effective_date"
                value={newForm.effective_date}
                onChange={(e) => setNewForm({ ...newForm, effective_date: e.target.value })}
              />
            </label>
            <label>
              <div className="muted" style={{ fontSize: 12 }}>Expiration Date</div>
              <input
                type="date"
                className="input"
                name="expiration_date"
                value={newForm.expiration_date}
                onChange={(e) => setNewForm({ ...newForm, expiration_date: e.target.value })}
              />
            </label>
            <label>
              <div className="muted" style={{ fontSize: 12 }}>Renewal Notice (days)</div>
              <input
                type="number"
                min="0"
                className="input"
                name="renewal_notice_days"
                value={newForm.renewal_notice_days}
                onChange={(e) =>
                  setNewForm({ ...newForm, renewal_notice_days: e.target.value })
                }
              />
            </label>
            <label>
              <div className="muted" style={{ fontSize: 12 }}>Tags</div>
              <input
                className="input"
                name="tags"
                value={newForm.tags}
                onChange={(e) => setNewForm({ ...newForm, tags: e.target.value })}
                placeholder="comma-separated tags"
              />
            </label>
          </div>
          <label>
            <div className="muted" style={{ fontSize: 12 }}>Notes</div>
            <textarea
              className="input"
              rows={2}
              name="notes"
              value={newForm.notes}
              onChange={(e) => setNewForm({ ...newForm, notes: e.target.value })}
            />
          </label>
          <label style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' }}>
            <input
              type="checkbox"
              style={{ width: 'auto', flexShrink: 0 }}
              name="is_public"
              checked={newForm.is_public}
              onChange={(e) => setNewForm({ ...newForm, is_public: e.target.checked })}
            />
            <span>Publish to public repository endpoint</span>
          </label>
          <label style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' }}>
            <input
              type="checkbox"
              style={{ width: 'auto', flexShrink: 0 }}
              name="auto_unpublish_on_expire"
              checked={newForm.auto_unpublish_on_expire}
              onChange={(e) => setNewForm({ ...newForm, auto_unpublish_on_expire: e.target.checked })}
            />
            <span>Auto-unpublish from Public Portal after Expiration Date</span>
          </label>
          <div style={{ display: 'flex', gap: 8 }}>
            <BusyButton type="submit" className="btn primary" busy={savingNew}>
              {savingNew ? 'Saving...' : 'Save Record'}
            </BusyButton>
            <button
              type="button"
              className="btn"
              onClick={() => setTab('repository')}
            >
              Cancel
            </button>
          </div>
        </form>
      )}

      {tab === 'repository' && (
      <>
      {expiringCount > 0 && (
        <div
          className="card"
          style={{
            background: 'var(--cd-amber-50)',
            border: '1px solid var(--cd-amber-300)',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            gap: 12,
          }}
        >
          <div>
            <strong>Renewal / Expiration Alert:</strong> {expiringCount} record
            {expiringCount === 1 ? ' is' : 's are'} expired or approaching expiration.
          </div>
          <button
            type="button"
            className="btn sm"
            onClick={() => setExpiringOnly((v) => !v)}
          >
            {expiringOnly ? 'Show All Records' : 'Filter Expiring / Expired'}
          </button>
        </div>
      )}

      <div
        className="card"
        style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'center' }}
      >
        <input
          className="input"
          aria-label="Search records"
          style={{ flex: '1 1 220px' }}
          placeholder="Search title, doc #, counterparty, tags..."
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <select
          className="input"
          aria-label="Filter records by category"
          style={{ width: 'auto' }}
          value={categoryFilter}
          onChange={(e) => setCategoryFilter(e.target.value)}
        >
          <option value="">All Categories</option>
          {CATEGORIES.map((c) => (
            <option key={c} value={c}>{c}</option>
          ))}
        </select>
        <select
          className="input"
          aria-label="Filter records by status"
          style={{ width: 'auto' }}
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
        >
          <option value="">All Statuses</option>
          {STATUSES.map((s) => (
            <option key={s} value={s}>{s}</option>
          ))}
        </select>
        <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 14, cursor: 'pointer' }}>
          <input
            type="checkbox"
            style={{ width: 'auto', flexShrink: 0 }}
            checked={expiringOnly}
            onChange={(e) => setExpiringOnly(e.target.checked)}
          />
          <span>Expiring / Expired only</span>
        </label>
      </div>

      <div className={`split-detail-layout${selected ? '' : ' single'}`}>
        <div className="card" role="region" aria-label="Public records repository" tabIndex={0} style={{ overflowX: 'auto' }}>
          {list.error && <LoadError message={list.error} onRetry={loadRecords} />}
          {list.loading && !items.length ? (
            <LoadingSkeleton variant="table" label="Loading repository records…" />
          ) : items.length === 0 ? !list.error && (
            <EmptyState>No repository records match the current filters.</EmptyState>
          ) : (
            <>
            <div role="region" aria-label="Public records and contracts (scrollable)" tabIndex={0} style={{ overflowX: 'auto' }}>
            <DataTable aria-label="Public records and contracts" style={{ width: '100%', borderCollapse: 'collapse' }}>
              <thead>
                <tr style={{ textAlign: 'left', borderBottom: '1px solid var(--cd-gray-200)' }}>
                  <th scope="col" style={{ padding: '8px 6px' }}>Doc #</th>
                  <th scope="col" style={{ padding: '8px 6px' }}>Title</th>
                  {!selected && <th scope="col" style={{ padding: '8px 6px' }}>Category</th>}
                  {!selected && <th scope="col" style={{ padding: '8px 6px' }}>Counterparty</th>}
                  <th scope="col" style={{ padding: '8px 6px' }}>Expires</th>
                  <th scope="col" style={{ padding: '8px 6px' }}>Status</th>
                  {!selected && <th scope="col" style={{ padding: '8px 6px' }}>Files</th>}
                </tr>
              </thead>
              <tbody>
                {pg.pageItems.map((rec) => {
                  const isSel = selected?.id === rec.id;
                  return (
                    <tr
                      key={rec.id}
                      onClick={() => openDetail(rec)}
                      style={{
                        cursor: 'pointer',
                        borderBottom: '1px solid var(--cd-gray-100)',
                        background: isSel ? 'var(--cd-blue-50)' : 'transparent',
                      }}
                    >
                      <td style={{ padding: '8px 6px', whiteSpace: 'nowrap' }}>
                        {rec.doc_number || '—'}
                      </td>
                      <td style={{ padding: '8px 6px' }}>
                        <button type="button" className="link-btn" aria-current={isSel || undefined} onClick={(e) => { e.stopPropagation(); openDetail(rec); }}>
                          {rec.title}
                        </button>
                        <ExpiryBadge flag={rec.expiry_flag} />
                        {rec.is_public && (
                          <span className="badge" style={{ marginLeft: 6 }}>
                            Public
                          </span>
                        )}
                      </td>
                      {!selected && <td style={{ padding: '8px 6px' }}>{rec.category}</td>}
                      {!selected && <td style={{ padding: '8px 6px' }}>{rec.counterparty || '—'}</td>}
                      <td style={{ padding: '8px 6px', whiteSpace: 'nowrap' }}>
                        {formatDateOnly(rec.expiration_date, '—')}
                      </td>
                      <td style={{ padding: '8px 6px' }}><StatusBadge status={rec.status} /></td>
                      {!selected && <td style={{ padding: '8px 6px' }}>{(rec.files || []).length}</td>}
                    </tr>
                  );
                })}
              </tbody>
            </DataTable>
            </div>
            <Pagination
              page={pg.page}
              totalPages={pg.totalPages}
              totalItems={pg.totalItems}
              pageSize={pg.pageSize}
              onPageChange={pg.setPage}
              onPageSizeChange={pg.setPageSize}
            />
            <LoadMore list={list} noun="records" />
            </>
          )}
        </div>

        {selected && editForm && (
          <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 12 }}>
              <h2 ref={recordHeadingRef} tabIndex={-1} style={{ margin: 0, minWidth: 0, overflowWrap: 'anywhere' }}>{selected.title}</h2>
              <button
                type="button"
                className="btn sm"
                onClick={() => closeDetail()}
              >
                Close
              </button>
            </div>

            <form onSubmit={handleSaveEdit} style={{ display: 'grid', gap: 10 }}>
              <FormError error={editError} />
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))', gap: 8 }}>
                <label>
                  <div className="muted" style={{ fontSize: 12 }}>Doc #</div>
                  <input
                    className="input"
                    disabled={!canManage}
                    name="doc_number"
                    value={editForm.doc_number}
                    onChange={(e) => setEditForm({ ...editForm, doc_number: e.target.value })}
                  />
                </label>
                <label>
                  <div className="muted" style={{ fontSize: 12 }}>Category</div>
                  <select
                    className="input"
                    disabled={!canManage}
                    name="category"
                    value={editForm.category}
                    onChange={(e) => setEditForm({ ...editForm, category: e.target.value })}
                  >
                    {CATEGORIES.map((c) => (
                      <option key={c} value={c}>{c}</option>
                    ))}
                  </select>
                </label>
                <label>
                  <div className="muted" style={{ fontSize: 12 }}>Status</div>
                  <select
                    className="input"
                    disabled={!canManage}
                    name="status"
                    value={editForm.status}
                    onChange={(e) => setEditForm({ ...editForm, status: e.target.value })}
                  >
                    {STATUSES.map((s) => (
                      <option key={s} value={s}>{s}</option>
                    ))}
                  </select>
                </label>
                <label>
                  <div className="muted" style={{ fontSize: 12 }}>Renewal Notice (days)</div>
                  <input
                    type="number"
                    min="0"
                    className="input"
                    disabled={!canManage}
                    name="renewal_notice_days"
                    value={editForm.renewal_notice_days}
                    onChange={(e) =>
                      setEditForm({ ...editForm, renewal_notice_days: e.target.value })
                    }
                  />
                </label>
                <label>
                  <div className="muted" style={{ fontSize: 12 }}>Effective Date</div>
                  <input
                    type="date"
                    className="input"
                    disabled={!canManage}
                    name="effective_date"
                    value={editForm.effective_date}
                    onChange={(e) =>
                      setEditForm({ ...editForm, effective_date: e.target.value })
                    }
                  />
                </label>
                <label>
                  <div className="muted" style={{ fontSize: 12 }}>Expiration Date</div>
                  <input
                    type="date"
                    className="input"
                    disabled={!canManage}
                    name="expiration_date"
                    value={editForm.expiration_date}
                    onChange={(e) =>
                      setEditForm({ ...editForm, expiration_date: e.target.value })
                    }
                  />
                </label>
              </div>
              <label>
                <div className="muted" style={{ fontSize: 12 }}>Title</div>
                <input
                  className="input"
                  disabled={!canManage}
                  name="title"
                  value={editForm.title}
                  onChange={(e) => setEditForm({ ...editForm, title: e.target.value })}
                />
              </label>
              <label>
                <div className="muted" style={{ fontSize: 12 }}>Counterparty</div>
                <input
                  className="input"
                  disabled={!canManage}
                  name="counterparty"
                  value={editForm.counterparty}
                  onChange={(e) => setEditForm({ ...editForm, counterparty: e.target.value })}
                />
              </label>
              <label>
                <div className="muted" style={{ fontSize: 12 }}>Tags</div>
                <input
                  className="input"
                  disabled={!canManage}
                  name="tags"
                  value={editForm.tags}
                  onChange={(e) => setEditForm({ ...editForm, tags: e.target.value })}
                />
              </label>
              <label>
                <div className="muted" style={{ fontSize: 12 }}>Notes</div>
                <textarea
                  className="input"
                  rows={2}
                  disabled={!canManage}
                  name="notes"
                  value={editForm.notes}
                  onChange={(e) => setEditForm({ ...editForm, notes: e.target.value })}
                />
              </label>
              <label style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  style={{ width: 'auto', flexShrink: 0 }}
                  disabled={!canManage}
                  name="is_public"
                  checked={editForm.is_public}
                  onChange={(e) => setEditForm({ ...editForm, is_public: e.target.checked })}
                />
                <span>Publicly visible</span>
              </label>
              <label style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  style={{ width: 'auto', flexShrink: 0 }}
                  disabled={!canManage}
                  name="auto_unpublish_on_expire"
                  checked={editForm.auto_unpublish_on_expire}
                  onChange={(e) => setEditForm({ ...editForm, auto_unpublish_on_expire: e.target.checked })}
                />
                <span>Auto-unpublish from Public Portal after Expiration Date</span>
              </label>

              {canManage && (
                <div style={{ display: 'flex', gap: 8, justifyContent: 'space-between' }}>
                  <BusyButton type="submit" className="btn primary" busy={savingEdit}>
                    {savingEdit ? 'Saving...' : 'Save Changes'}
                  </BusyButton>
                  <button
                    type="button"
                    className="btn danger"
                    onClick={() => handleDeleteRecord(selected)}
                  >
                    Delete Record
                  </button>
                </div>
              )}
            </form>

            <div style={{ borderTop: '1px solid var(--cd-gray-200)', paddingTop: 12 }}>
              <h3 style={{ margin: '0 0 8px' }}>Attached Files</h3>
              {canManage && (
                <div
                  onDragOver={(e) => {
                    e.preventDefault();
                    setDragOver(true);
                  }}
                  onDragLeave={() => setDragOver(false)}
                  onDrop={(e) => {
                    e.preventDefault();
                    setDragOver(false);
                    uploadFiles(e.dataTransfer.files);
                  }}
                  style={{
                    border: `2px dashed ${dragOver ? 'var(--cd-blue-600)' : 'var(--cd-slate-300)'}`,
                    borderRadius: 8,
                    padding: 12,
                    textAlign: 'center',
                    marginBottom: 10,
                    background: dragOver ? 'var(--cd-blue-50)' : 'var(--cd-slate-50)',
                  }}
                >
                  <div style={{ fontSize: 13, marginBottom: 6 }}>
                    {uploading ? 'Uploading...' : 'Drag & drop files here or choose a file'}
                  </div>
                  <input
                    type="file"
                    aria-label="Upload record files"
                    multiple
                    aria-disabled={uploading || undefined}
                    onChange={(e) => {
                      if (uploading) return;
                      uploadFiles(Array.from(e.target.files || []));
                      e.target.value = '';
                    }}
                  />
                </div>
              )}

              {(selected.files || []).length === 0 ? (
                <EmptyState>No files attached.</EmptyState>
              ) : (
                <ul style={{ listStyle: 'none', padding: 0, margin: 0, display: 'grid', gap: 6 }}>
                  {selected.files.map((f) => (
                    <li
                      key={f.id}
                      style={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'center',
                        padding: '6px 8px',
                        border: '1px solid var(--cd-gray-200)',
                        borderRadius: 6,
                        gap: 8,
                      }}
                    >
                      <div style={{ minWidth: 0 }}>
                        <a
                          href={`/api/records/files/${f.id}/download`}
                          target="_blank"
                          rel="noreferrer"
                          style={{ fontWeight: 500 }}
                        >
                          {f.filename}
                        <span className="sr-only"> (opens in new tab)</span></a>
                        <div className="muted" style={{ fontSize: 12 }}>
                          {formatSize(f.size_bytes)} · {formatDate(f.created_at)}
                        </div>
                      </div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexShrink: 0 }}>
                        {(f.content_type === 'application/pdf' || /\.pdf$/i.test(f.filename || '')) && (
                          <PdfComplianceButton url={`/api/records/files/${f.id}/compliance`} title={f.filename} label="Check PDF" />
                        )}
                        {canManage && (
                          <button
                            type="button"
                            className="btn sm danger"
                            aria-label={`Remove file ${f.filename || f.id}`}
                            onClick={() => handleDeleteFile(f.id)}
                          >
                            Remove
                          </button>
                        )}
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        )}
      </div>
      </>
      )}

      {tab === 'notifications' && canManage && (
        <ModuleNotificationsCard
          moduleId="records"
          title={foiaOn ? 'Records & FOIA Email Notifications' : 'Records Email Notifications'}
          events={RECORDS_NOTIFICATION_EVENTS.filter((e) => foiaOn || e.key !== 'records_foia')}
        />
      )}

      {editingFoia && (
        <ModalDialog
          ariaLabelledBy="edit-foia-title"
          onClose={() => { if (!savingFoia) setEditingFoia(null); }}
          className="modal-backdrop"
        >
          <div className="modal-card md">
            <ModalHeader id="edit-foia-title" onClose={() => { if (!savingFoia) setEditingFoia(null); }}>Edit FOIA Request — {editingFoia.request_number}</ModalHeader>
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                setSavingFoia(true);
                try {
                  const { id, request_number: _number, ...form } = editingFoia;
                  const row = foiaItems.find((x) => x.id === id) || {};
                  const base = Object.fromEntries(Object.keys(form).map((k) => [k, row[k] || '']));
                  const updated = await api(`/api/records/requests/${id}`, {
                    method: 'PATCH',
                    body: JSON.stringify(editedFields(base, form)),
                  });
                  setFoiaItems((prev) => prev.map((x) => (x.id === editingFoia.id ? updated : x)));
                  setEditingFoia(null);
                  showToast('FOIA details saved', 'ok');
                } catch (err) {
                  showToast(err.message || 'Failed to save FOIA details', 'error');
                } finally {
                  setSavingFoia(false);
                }
              }}
              style={{ display: 'grid', gap: '.75rem' }}
            >
              <div className="row">
                <div className="field" style={{ flex: 1, minWidth: 160 }}>
                  <label htmlFor="foia-edit-assigned">Assigned To</label>
                  <input id="foia-edit-assigned" value={editingFoia.assigned_to} onChange={(e) => { const { value } = e.target; setEditingFoia((f) => ({ ...f, assigned_to: value })); }} />
                </div>
                <div className="field" style={{ minWidth: 150 }}>
                  <label htmlFor="foia-edit-due">Due Date</label>
                  <input id="foia-edit-due" type="date" value={editingFoia.due_date} onChange={(e) => { const { value } = e.target; setEditingFoia((f) => ({ ...f, due_date: value })); }} />
                </div>
              </div>
              <div className="field">
                <label htmlFor="foia-edit-fee">Fee Estimate</label>
                <input id="foia-edit-fee" value={editingFoia.fee_estimate} onChange={(e) => { const { value } = e.target; setEditingFoia((f) => ({ ...f, fee_estimate: value })); }} placeholder="e.g. $25.00" />
              </div>
              <div className="field">
                <label htmlFor="foia-edit-notes">Response Notes</label>
                <textarea id="foia-edit-notes" rows={3} value={editingFoia.response_notes} onChange={(e) => { const { value } = e.target; setEditingFoia((f) => ({ ...f, response_notes: value })); }} />
              </div>
              <div className="actions" style={{ justifyContent: 'flex-end' }}>
                <BusyButton type="button" className="btn" busy={savingFoia} onClick={() => setEditingFoia(null)}>Cancel</BusyButton>
                <BusyButton type="submit" className="btn primary" busy={savingFoia}>{savingFoia ? 'Saving…' : 'Save Details'}</BusyButton>
              </div>
            </form>
          </div>
        </ModalDialog>
      )}
      {overrideDialog}
    </div>
  );
}

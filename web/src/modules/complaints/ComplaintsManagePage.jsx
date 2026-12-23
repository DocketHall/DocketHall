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
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import ModalHeader from '../../core/ModalHeader.jsx';
import DataTable from '../../core/DataTable.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { handleTabListKeyDown } from '../../core/a11y.js';
import ModalDialog from '../../core/ModalDialog.jsx';
import { api, formatDate, formatSize, hasPermission, formatDateOnly, formatLocalDate, todayIso } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';
import { pushAppUrl, useUrlTab } from '../../core/useUrlTab.js';
import Pagination, { usePagination } from '../../core/Pagination.jsx';

import { editedFields, rebaseEdit } from '../records/shared/editDiff.js';
import LoadError from '../../core/LoadError.jsx';
import { LoadMore } from '../records/shared/ListStatus.jsx';
import { useDetailFromUrl } from '../records/shared/useDetailFromUrl.js';
import { usePagedList } from '../records/shared/usePagedList.js';
import AssetsManageTab from './AssetsManageTab.jsx';
import { OralIntakeTab, ReinspectionQueueTab, WorkOrdersTab } from './ComplaintsSecondaryTabs.jsx';
import { useFeature } from '../../core/features.js';

const QUEUE_PAGE_SIZE = 500;
const EMPTY_STATS = { total: 0, open_count: 0, overdue_nov_count: 0, avg_resolution_days: null };
const COMPLAINT_TABS = ['queue', 'reinspection', 'work_orders', 'assets', 'intake'];
import {
  ASSISTING_AGENCIES,
  COMPLAINT_STATUSES,
  ENFORCEMENT_STAGES,
  ComplaintStatusBadge,
} from './constants.jsx';
import { announce } from '../../core/announce.js';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import { usePageTitle } from '../../core/pageTitle.js';
import { focusElement, useViewFocus } from '../../core/useViewFocus.js';
import { holdFocus } from '../agendas/holdFocus.js';
import { warnPdf } from '../agendas/warnPdf.js';

const EMPTY_INTAKE = {
  intake_channel: 'oral',
  is_anonymous: false,
  complainant_name: '',
  complainant_phone: '',
  subject_property_address: '',
  subject_person_name: '',
  ordinance_section: '',
  date_observed: '',
  conduct_description: '',
};

const emptyNov = (me) => ({
  issuing_official: me?.username || '',
  violation_date: '',
  violation_time: '',
  required_action: '',
  compliance_deadline: '',
});

const emptyReinspection = (me) => ({
  inspect_date: '',
  inspector: me?.username || '',
  outcome: 'scheduled',
  notes: '',
  resolve_if_compliant: false,
});

const caseToForm = (c) => ({
  status: c.status || 'submitted',
  assigned_to: c.assigned_to || '',
  assisting_agency: c.assisting_agency || 'City Staff',
  ordinance_section: c.ordinance_section || '',
  subject_property_address: c.subject_property_address || '',
  subject_person_name: c.subject_person_name || '',
  investigation_report: c.investigation_report || '',
  internal_notes: c.internal_notes || '',
  council_meeting_date: c.council_meeting_date || '',
  final_resolution: c.final_resolution || '',
  code_section_id: c.code_section_id || 0,
  enforcement_stage: c.enforcement_stage || 'intake',
  reinspection_date: c.reinspection_date || '',
  citation_amount: c.citation_amount || '',
});

const workOrderToForm = (wo) => ({
  assigned_crew: wo.assigned_crew || '',
  priority: wo.priority || 'normal',
  asset_id: wo.asset_id || '',
  estimated_cost: wo.estimated_cost || '',
  completion_notes: wo.completion_notes || '',
});

function DocStatusBadges({ doc }) {
  const badge = (label, background, color) => (
    <span className="badge" style={{ background, color, marginLeft: 6 }}>{label}</span>
  );
  return (
    <>
      {doc.pending_review && badge('Awaiting review', '#fef3c7', '#92400e')}
      {doc.is_confidential && badge('Confidential', '#fee2e2', '#991b1b')}
      {!doc.pending_review && !doc.is_confidential && badge('Public', '#dcfce7', '#166534')}
    </>
  );
}

export default function ComplaintsManagePage({ me, initialId = null, initialTab = '' }) {
  const showToast = useToast();
  const canViewPrivate = hasPermission(me, 'complaints.view_private');
  const [q, setQ] = useState('');
  const [statusFilter, setStatusFilter] = useState('');

  const workOrdersOn = useFeature('complaints', 'work_orders');
  const novOn = useFeature('complaints', 'nov_enforcement');
  const tabs = useMemo(() => COMPLAINT_TABS.filter((t) => t !== 'work_orders' || workOrdersOn), [workOrdersOn]);
  const [tab, setTab] = useUrlTab('complaints-manage', tabs, 'queue', initialTab);
  const [oralForm, setOralForm] = useState(EMPTY_INTAKE);
  const [savingOral, setSavingOral] = useState(false);

  const [selected, setSelected] = useState(null);
  // The open case's form plus the values it was opened with, so a save sends only edits.
  const [edit, setEdit] = useState(null);
  const editForm = edit?.form;
  const setEditForm = (form) => setEdit((prev) => ({ ...prev, form }));
  const selectedIdRef = useRef(null);
  const [saving, setSaving] = useState(false);

  const [showNov, setShowNov] = useState(false);
  const [novForm, setNovForm] = useState(() => emptyNov(me));
  const [issuingNov, setIssuingNov] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [docConfidential, setDocConfidential] = useState(false);
  const [docCategory, setDocCategory] = useState('investigation_report');
  const [stats, setStats] = useState(EMPTY_STATS);
  const [msgText, setMsgText] = useState('');
  const [msgInternal, setMsgInternal] = useState(false);
  const [sendingMsg, setSendingMsg] = useState(false);

  const [codeSections, setCodeSections] = useState([]);
  const [editingWo, setEditingWo] = useState(null);
  const [savingWo, setSavingWo] = useState(false);
  const [creatingWo, setCreatingWo] = useState(false);
  const [reinspForm, setReinspForm] = useState(() => emptyReinspection(me));
  const [savingReinsp, setSavingReinsp] = useState(false);
  // Persistent form errors (the toast alone is not tied to a field).
  const [errors, setErrors] = useState({});
  const setError = useCallback((key, value) => setErrors((prev) => ({ ...prev, [key]: value })), []);
  const detailHeadingRef = useViewFocus(selected?.id);
  const pageHeadingRef = useRef(null);
  usePageTitle(tab === 'queue' && selected ? selected.complaint_number
    : { reinspection: 'Reinspection and Deadlines', intake: 'Log Complaint', work_orders: 'Work Orders', assets: 'Assets' }[tab] || '');

  const loadQueuePage = useCallback(async (offset) => {
    const params = new URLSearchParams();
    if (q.trim()) params.set('q', q.trim());
    if (statusFilter) params.set('status', statusFilter);
    if (offset) params.set('offset', String(offset));
    const qs = params.toString();
    const data = await api(`/api/complaints${qs ? `?${qs}` : ''}`);
    if (data.stats) setStats(data.stats);
    return data.items || [];
  }, [q, statusFilter]);
  const queue = usePagedList(loadQueuePage, { pageSize: QUEUE_PAGE_SIZE, delay: q ? 150 : 0 });
  const { items, reload: loadAll } = queue;
  const pg = usePagination(items, 25);

  const loadWorkOrders = useCallback(async () => {
    const rows = await api('/api/complaints/work-orders');
    return Array.isArray(rows) ? rows : [];
  }, []);
  // These two lists are always complete, so they never offer another page.
  const workOrders = usePagedList(loadWorkOrders, { pageSize: Infinity, enabled: tab === 'work_orders' });
  const { items: woList, setItems: setWoList } = workOrders;

  const loadReinspections = useCallback(async () => {
    const rows = await api('/api/complaints/reinspections/queue');
    return Array.isArray(rows) ? rows : [];
  }, []);
  const reinspections = usePagedList(loadReinspections, { pageSize: Infinity, enabled: tab === 'reinspection' });

  /** Show newer server data for the open case without losing unsaved edits. */
  const applyCase = useCallback((updated, sent = {}) => {
    if (!updated?.id || selectedIdRef.current !== updated.id) return;
    setSelected(updated);
    setEdit((prev) => (prev
      ? rebaseEdit({ base: { ...prev.base, ...sent }, form: prev.form }, caseToForm(updated))
      : prev));
  }, []);

  useEffect(() => {
    const fresh = items.find((r) => r.id === selectedIdRef.current);
    if (fresh) applyCase(fresh);
  }, [items, applyCase]);

  useEffect(() => {
    const onAiAction = () => loadAll();
    window.addEventListener('dockethall:ai-action', onAiAction);
    return () => window.removeEventListener('dockethall:ai-action', onAiAction);
  }, [loadAll]);

  useEffect(() => {
    fetch('/api/codification/public')
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        const list = [];
        for (const ch of d?.chapters || []) {
          for (const sec of ch.sections || []) {
            list.push({
              id: sec.id,
              section_number: sec.section_number,
              title: sec.title,
              summary: sec.summary || '',
              label: `§ ${sec.section_number} — ${sec.title}`,
            });
          }
        }
        setCodeSections(list);
      })
      .catch(() => {});
  }, []);

  // Drafts belong to one case: a reply or notice must never follow staff to another one.
  function resetCaseDrafts() {
    setShowNov(false);
    setNovForm(emptyNov(me));
    setReinspForm(emptyReinspection(me));
    setMsgText('');
    setMsgInternal(false);
    setDocConfidential(false);
    setDocCategory('investigation_report');
    setErrors({});
  }

  function openCase(c, pushUrl = true) {
    if (selectedIdRef.current !== c.id) {
      resetCaseDrafts();
      selectedIdRef.current = c.id;
      setSelected(c);
      const form = caseToForm(c);
      setEdit({ base: form, form });
    }
    if (tab !== 'queue') setTab('queue', { skipUrl: true });
    const target = `/app/complaints-manage/${c.id}`;
    if (pushUrl && location.pathname !== target) pushAppUrl(target);
  }

  function closeCase(pushUrl = true) {
    selectedIdRef.current = null;
    setSelected(null);
    setEdit(null);
    resetCaseDrafts();
    if (pushUrl && location.pathname !== '/app/complaints-manage') pushAppUrl('/app/complaints-manage');
  }

  const fetchCase = (id) => api(`/api/complaints/${id}`);

  useDetailFromUrl({
    initialId,
    selectedId: selected?.id,
    items,
    ready: queue.loaded || Boolean(queue.error),
    onOpen: (c) => openCase(c, false),
    onClose: () => closeCase(false),
    fetchOne: fetchCase,
    onError: (err) => showToast(err.message || 'That complaint could not be opened', 'error'),
  });

  async function openById(id) {
    try {
      openCase(items.find((x) => x.id === id) || await fetchCase(id));
    } catch (err) {
      showToast(err.message || 'That complaint could not be opened', 'error');
    }
  }

  async function handleLogOral(e) {
    e.preventDefault();
    if (savingOral) return;
    setSavingOral(true);
    setError('oral', null);
    try {
      const created = await api('/api/complaints', {
        method: 'POST',
        body: JSON.stringify(oralForm),
      });
      showToast(`Logged ${created.complaint_number}`, 'ok');
      setOralForm(EMPTY_INTAKE);
      openCase(created);
      await loadAll();
    } catch (err) {
      setError('oral', err);
    } finally {
      setSavingOral(false);
    }
  }

  async function handleSaveCase(e) {
    e.preventDefault();
    if (!selected || !edit) return;
    const changes = editedFields(edit.base, edit.form);
    if (!Object.keys(changes).length) {
      showToast('No changes to save', 'ok');
      return;
    }
    setSaving(true);
    setError('case', null);
    try {
      const updated = await api(`/api/complaints/${selected.id}`, {
        method: 'PATCH',
        body: JSON.stringify(changes),
      });
      applyCase(updated, changes);
      showToast('Complaint updated', 'ok');
      await loadAll();
    } catch (err) {
      setError('case', err);
    } finally {
      setSaving(false);
    }
  }

  async function handleIssueNov(e) {
    e.preventDefault();
    if (!selected || issuingNov) return;
    setIssuingNov(true);
    setError('nov', null);
    try {
      const updated = await api(`/api/complaints/${selected.id}/nov`, {
        method: 'POST',
        body: JSON.stringify({
          issuing_official: novForm.issuing_official,
          violation_datetime: [novForm.violation_date, novForm.violation_time].filter(Boolean).join('T'),
          required_action: novForm.required_action,
          compliance_deadline: novForm.compliance_deadline,
        }),
      });
      if (selectedIdRef.current === updated.id) {
        applyCase(updated);
        setShowNov(false);
        setNovForm(emptyNov(me));
        // The notice form, with the pressed button, has just closed.
        setTimeout(() => focusElement(detailHeadingRef.current), 0);
      }
      showToast('Notice of Violation issued', 'ok');
      await loadAll();
    } catch (err) {
      setError('nov', err);
    } finally {
      setIssuingNov(false);
    }
  }

  async function handleUploadDoc(fileList) {
    if (!selected || uploading || !fileList || fileList.length === 0) return;
    setUploading(true);
    try {
      for (const f of Array.from(fileList)) {
        const fd = new FormData();
        fd.append('file', f);
        fd.append('doc_category', docCategory);
        fd.append('is_confidential', String(docConfidential));
        fd.append('title', f.name);
        applyCase(await api(`/api/complaints/${selected.id}/documents`, {
          method: 'POST',
          body: fd,
        }));
      }
      showToast('Document uploaded', 'ok');
      await loadAll();
      if (!docConfidential) for (const f of Array.from(fileList)) await warnPdf(f, showToast);
    } catch (err) {
      showToast(err.message || 'Failed to upload document', 'error');
    } finally {
      setUploading(false);
    }
  }

  async function handleDocVisibility(d, confidential) {
    const restore = holdFocus();
    if (!confidential && !(await confirmAction({
      message: `Show ${d.filename} in the public Complaint Log Book? Anyone will be able to download it. Check first that it does not identify the complainant.`,
      confirmLabel: 'Make Public',
      danger: true,
    }))) return;
    applyCase(await api(`/api/complaints/${selected.id}/documents/${d.id}`, {
      method: 'PATCH',
      body: JSON.stringify({ is_confidential: confidential }),
    }));
    showToast(confidential ? 'Document is now confidential' : 'Document is now public', 'ok');
    await loadAll();
    restore();
  }

  async function handleDeleteDoc(d) {
    const restore = holdFocus();
    if (!(await confirmAction({ message: `Delete ${d.filename}? The file cannot be recovered.`, confirmLabel: 'Delete', danger: true }))) return;
    applyCase(await api(`/api/complaints/${selected.id}/documents/${d.id}`, { method: 'DELETE' }));
    showToast('Document deleted', 'ok');
    await loadAll();
    restore();
  }

  async function handleCreateWorkOrder() {
    setCreatingWo(true);
    try {
      const wo = await api('/api/complaints/work-orders', {
        method: 'POST',
        body: JSON.stringify({
          source_complaint_id: selected.id,
          category: 'Other',
          location: selected.subject_property_address || '',
          description: `From ${selected.complaint_number}: ${selected.conduct_description}`.slice(0, 5000), // the most a work order takes
          assigned_crew: 'Public Works',
        }),
      });
      showToast(`Created Work Order ${wo.work_order_number}`, 'ok');
      setTab('work_orders');
      // The pressed button leaves with the case panel.
      setTimeout(() => focusElement(pageHeadingRef.current), 0);
    } catch (err) {
      setError('case', err);
    } finally {
      setCreatingWo(false);
    }
  }

  async function handleDeleteCase(c) {
    if (!(await confirmAction(`Delete complaint ${c.complaint_number}?`))) return;
    try {
      await api(`/api/complaints/${c.id}`, { method: 'DELETE' });
      showToast('Complaint deleted', 'ok');
      closeCase();
      await loadAll();
    } catch (err) {
      showToast(err.message || 'Failed to delete complaint', 'error');
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <div>
        <h1 ref={pageHeadingRef} tabIndex={-1} style={{ margin: 0 }}>
          {tab === 'work_orders'
            ? 'Work Orders'
            : tab === 'assets'
              ? 'Assets & Preventive Maintenance'
              : 'Complaint Queue & Investigations'}
        </h1>
        <p className="muted" style={{ margin: '4px 0 0' }}>
          {tab === 'work_orders'
            ? 'Assign, schedule, and track 311 maintenance and field work orders.'
            : tab === 'assets'
              ? 'Manage municipal infrastructure assets, inspection schedules, and preventive maintenance.'
              : `Review resident complaints${novOn ? ', schedule code reinspections, and issue Notices of Violation' : ' and schedule code reinspections'}.`}
        </p>
      </div>

      {tab !== 'work_orders' && tab !== 'assets' && (
        <div className="tabs" role="tablist" aria-label="Complaint management sections" onKeyDown={handleTabListKeyDown}>
          <button role="tab" aria-selected={tab === 'queue'} tabIndex={tab === 'queue' ? 0 : -1} type="button" className={`btn sm${tab === 'queue' ? ' active' : ''}`} onClick={() => setTab('queue')}>
            Complaint Queue ({items.length})
          </button>
          <button role="tab" aria-selected={tab === 'reinspection'} tabIndex={tab === 'reinspection' ? 0 : -1} type="button" className={`btn sm${tab === 'reinspection' ? ' active' : ''}`} onClick={() => setTab('reinspection')}>
            Reinspection &amp; Deadlines
          </button>
          <button role="tab" aria-selected={tab === 'intake'} tabIndex={tab === 'intake' ? 0 : -1} type="button" className={`btn sm${tab === 'intake' ? ' active' : ''}`} onClick={() => setTab('intake')}>
            + Log Oral / Staff Complaint
          </button>
        </div>
      )}

      {tab === 'work_orders' && (
        <WorkOrdersTab list={workOrders} woList={woList} setWoList={setWoList} setEditingWo={setEditingWo} showToast={showToast} />
      )}
      {tab === 'assets' && (
        <AssetsManageTab />
      )}
      {tab === 'reinspection' && (
        <ReinspectionQueueTab list={reinspections} onOpen={openById} />
      )}
      {tab === 'intake' && (
        <OralIntakeTab oralForm={oralForm} setOralForm={setOralForm} handleLogOral={handleLogOral} saving={savingOral} error={errors.oral} />
      )}

      {tab === 'queue' && (
      <>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))', gap: 10 }}>
        <div className="card" style={{ margin: 0, padding: '.75rem 1rem' }}>
          <div className="muted" style={{ fontSize: 12 }}>Total Complaints</div>
          <div style={{ fontSize: '1.35rem', fontWeight: 700 }}>{stats.total}</div>
        </div>
        <div className="card" style={{ margin: 0, padding: '.75rem 1rem' }}>
          <div className="muted" style={{ fontSize: 12 }}>Open Cases</div>
          <div style={{ fontSize: '1.35rem', fontWeight: 700, color: '#2563eb' }}>{stats.open_count}</div>
        </div>
        <div className="card" style={{ margin: 0, padding: '.75rem 1rem', borderColor: stats.overdue_nov_count > 0 ? '#fca5a5' : undefined }}>
          <div className="muted" style={{ fontSize: 12 }}>Overdue NOV Deadlines</div>
          <div style={{ fontSize: '1.35rem', fontWeight: 700, color: stats.overdue_nov_count > 0 ? '#dc2626' : undefined }}>
            {stats.overdue_nov_count}
          </div>
        </div>
        <div className="card" style={{ margin: 0, padding: '.75rem 1rem' }}>
          <div className="muted" style={{ fontSize: 12 }}>Avg. Resolution</div>
          <div style={{ fontSize: '1.35rem', fontWeight: 700 }}>
            {stats.avg_resolution_days != null ? `${stats.avg_resolution_days}d` : '—'}
          </div>
        </div>
      </div>

      <div className="card" style={{ display: 'flex', flexWrap: 'wrap', gap: 10 }}>
        <input aria-label="Search #, property, complainant (staff only), ordinance"
          className="input"
          style={{ flex: '1 1 240px' }}
          placeholder="Search #, property, complainant (staff only), ordinance..."
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <select aria-label="Status Filter"
          className="input"
          style={{ width: 'auto' }}
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
        >
          <option value="">All Statuses</option>
          {COMPLAINT_STATUSES.map((s) => (
            <option key={s.value} value={s.value}>{s.label}</option>
          ))}
        </select>
      </div>

      <div className={`complaints-split-layout${selected ? '' : ' single'}`}>
        <div className="card" role="region" aria-label="Complaints queue" tabIndex={0} style={{ overflowX: 'auto' }}>
          {queue.error && <LoadError message={queue.error} onRetry={loadAll} />}
          {queue.loading && !items.length ? (
            <LoadingSkeleton variant="table" label="Loading complaints…" />
          ) : items.length === 0 ? !queue.error && (
            <EmptyState>No complaints match the current filters.</EmptyState>
          ) : (
            <>
            <div role="region" aria-label="Complaints and code enforcement cases (scrollable)" tabIndex={0} style={{ overflowX: 'auto' }}>
            <DataTable aria-label="Complaints and code enforcement cases" style={{ width: '100%', borderCollapse: 'collapse' }}>
              <thead>
                <tr style={{ textAlign: 'left', borderBottom: '1px solid #e5e7eb' }}>
                  <th scope="col" style={{ padding: '8px 6px' }}>#</th>
                  {!selected && <th scope="col" style={{ padding: '8px 6px' }}>Received</th>}
                  <th scope="col" style={{ padding: '8px 6px' }}>Property</th>
                  {!selected && <th scope="col" style={{ padding: '8px 6px' }}>Ordinance</th>}
                  <th scope="col" style={{ padding: '8px 6px' }}>Status</th>
                </tr>
              </thead>
              <tbody>
                {pg.pageItems.map((c) => (
                  <tr
                    key={c.id}
                    onClick={() => openCase(c)}
                    style={{
                      cursor: 'pointer',
                      borderBottom: '1px solid #f3f4f6',
                      background: selected?.id === c.id ? '#eff6ff' : 'transparent',
                    }}
                  >
                    <td style={{ padding: '8px 6px', whiteSpace: 'nowrap', fontWeight: 500 }}>
                      <button type="button" className="link-btn" data-focus-key={`complaint-${c.id}`} onClick={(e) => { e.stopPropagation(); e.currentTarget.focus(); openCase(c); }}>
                        {c.complaint_number}
                      </button>
                    </td>
                    {!selected && <td style={{ padding: '8px 6px', whiteSpace: 'nowrap' }}>{formatLocalDate(c.created_at)}</td>}
                    <td style={{ padding: '8px 6px' }}>{c.subject_property_address || '—'}</td>
                    {!selected && <td style={{ padding: '8px 6px' }}>{c.ordinance_section || '—'}</td>}
                    <td style={{ padding: '8px 6px' }}><ComplaintStatusBadge status={c.status} /></td>
                  </tr>
                ))}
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
            <LoadMore list={queue} noun="complaints" />
            </>
          )}
        </div>

        {selected && editForm && (
          <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 12, minWidth: 0 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 12 }}>
              <h2 ref={detailHeadingRef} tabIndex={-1} style={{ margin: 0, minWidth: 0, overflowWrap: 'anywhere' }}>{selected.complaint_number}</h2>
              <button
                type="button"
                className="btn sm"
                onClick={() => closeCase()}
              >
                Close
              </button>
            </div>

            <div
              style={{
                background: '#fffbeb',
                border: '1px solid #fcd34d',
                borderRadius: 6,
                padding: 10,
                fontSize: 13,
              }}
            >
              <strong>Confidential Complainant Data (Never in Public Log):</strong>
              {!canViewPrivate ? (
                <div className="muted">
                  Restricted — requires <code>complaints.view_private</code> permission.
                </div>
              ) : selected.is_anonymous ? (
                <div>Filed anonymously</div>
              ) : (
                <div>
                  {selected.complainant_name || 'No name'} · {selected.complainant_email || 'No email'} ·{' '}
                  {selected.complainant_phone || 'No phone'}
                  {selected.complainant_address ? ` · ${selected.complainant_address}` : ''}
                </div>
              )}
            </div>

            <div style={{ fontSize: 13 }}>
              <strong>Conduct Reported:</strong> {selected.conduct_description}
            </div>

            <form onSubmit={handleSaveCase} style={{ display: 'grid', gap: 10 }}>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(180px, 100%), 1fr))', gap: 8 }}>
                <label>
                  <div className="muted" style={{ fontSize: 12 }}>Status</div>
                  <select
                    className="input"
                    data-field="status"
                    value={editForm.status}
                    onChange={(e) => setEditForm({ ...editForm, status: e.target.value })}
                  >
                    {COMPLAINT_STATUSES.map((s) => (
                      <option key={s.value} value={s.value}>{s.label}</option>
                    ))}
                  </select>
                </label>
                <label>
                  <div className="muted" style={{ fontSize: 12 }}>Assisting Agency</div>
                  <select
                    className="input"
                    data-field="assisting_agency"
                    value={editForm.assisting_agency}
                    onChange={(e) => setEditForm({ ...editForm, assisting_agency: e.target.value })}
                  >
                    {ASSISTING_AGENCIES.map((a) => <option key={a} value={a}>{a}</option>)}
                  </select>
                </label>
                <label>
                  <div className="muted" style={{ fontSize: 12 }}>Assigned Staff</div>
                  <input
                    className="input"
                    data-field="assigned_to"
                    value={editForm.assigned_to}
                    onChange={(e) => setEditForm({ ...editForm, assigned_to: e.target.value })}
                  />
                </label>
                    <label>
                      <div className="muted" style={{ fontSize: 12 }}>Council / Board Meeting Date</div>
                      <input
                        type="date"
                        className="input"
                        data-field="council_meeting_date"
                    value={editForm.council_meeting_date}
                        onChange={(e) => setEditForm({ ...editForm, council_meeting_date: e.target.value })}
                      />
                    </label>
                    <label>
                      <div className="muted" style={{ fontSize: 12 }}>Enforcement Stage</div>
                      <select
                        className="input"
                        data-field="enforcement_stage"
                    value={editForm.enforcement_stage}
                        onChange={(e) => setEditForm({ ...editForm, enforcement_stage: e.target.value })}
                      >
                        {ENFORCEMENT_STAGES.map((st) => (
                          <option key={st.value} value={st.value}>{st.label}</option>
                        ))}
                      </select>
                    </label>
                    <label>
                      <div className="muted" style={{ fontSize: 12 }}>Next Reinspection Date</div>
                      <input
                        type="date"
                        className="input"
                        data-field="reinspection_date"
                    value={editForm.reinspection_date}
                        onChange={(e) => setEditForm({ ...editForm, reinspection_date: e.target.value })}
                      />
                    </label>
                    <label>
                      <div className="muted" style={{ fontSize: 12 }}>Citation / Fine Amount</div>
                      <input
                        className="input"
                        placeholder="e.g. $150.00"
                        data-field="citation_amount"
                    value={editForm.citation_amount}
                        onChange={(e) => setEditForm({ ...editForm, citation_amount: e.target.value })}
                      />
                    </label>
                    {codeSections.length > 0 && (
                      <label style={{ gridColumn: '1 / -1' }}>
                        <div className="muted" style={{ fontSize: 12 }}>Link City Code Section (§)</div>
                        <select
                          className="input"
                          data-field="code_section_id"
                    value={editForm.code_section_id || 0}
                          onChange={(e) => {
                            const cid = Number(e.target.value) || 0;
                            const sec = codeSections.find((s) => s.id === cid);
                            setEditForm({
                              ...editForm,
                              code_section_id: cid,
                              ordinance_section: sec ? sec.label : editForm.ordinance_section,
                            });
                          }}
                        >
                          <option value={0}>— Select Municipal Code Section (optional) —</option>
                          {codeSections.map((sec) => (
                            <option key={sec.id} value={sec.id}>{sec.label}</option>
                          ))}
                        </select>
                      </label>
                    )}
                  </div>
                  {selected.linked_code_section && (
                    <div style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 6, padding: 8, fontSize: 12 }}>
                      <strong>Cited Code § {selected.linked_code_section.section_number} ({selected.linked_code_section.title}):</strong>{' '}
                      <span className="muted">{selected.linked_code_section.summary || 'See Municipal Code.'}</span>
                    </div>
                  )}

              <label>
                <div className="muted" style={{ fontSize: 12 }}>
                  Written Investigation Report (PUBLIC — omit confidential complainant data!)
                </div>
                <textarea
                  className="input"
                  rows={3}
                  data-field="investigation_report"
                    value={editForm.investigation_report}
                  onChange={(e) => setEditForm({ ...editForm, investigation_report: e.target.value })}
                />
              </label>

              <label>
                <div className="muted" style={{ fontSize: 12 }}>
                  Internal Staff Notes (PRIVATE — staff only)
                </div>
                <textarea
                  className="input"
                  rows={2}
                  data-field="internal_notes"
                    value={editForm.internal_notes}
                  onChange={(e) => setEditForm({ ...editForm, internal_notes: e.target.value })}
                />
              </label>

              <label>
                <div className="muted" style={{ fontSize: 12 }}>
                  Final Resolution (PUBLIC Log Book)
                </div>
                <textarea
                  className="input"
                  rows={2}
                  data-field="final_resolution"
                    value={editForm.final_resolution}
                  onChange={(e) => setEditForm({ ...editForm, final_resolution: e.target.value })}
                />
              </label>

              <FormError error={errors.case} />
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', justifyContent: 'space-between' }}>
                <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                  <BusyButton type="submit" className="btn primary" busy={saving}>
                    {saving ? 'Saving...' : 'Save Case'}
                  </BusyButton>
                  {novOn && (
                    <>
                  <button
                    type="button"
                    className="btn"
                    aria-expanded={showNov}
                    onClick={() => setShowNov((v) => !v)}
                  >
                    Issue Notice of Violation
                  </button>
                  <a
                    className="btn"
                    href={`/api/complaints/${selected.id}/nov-pdf`}
                    target="_blank"
                    rel="noreferrer"
                  >
                    NOV / Citation PDF
                  <span className="sr-only"> (opens in new tab)</span></a>
                    </>
                  )}
                  {workOrdersOn && (
                  <BusyButton
                    type="button"
                    className="btn"
                    busy={creatingWo}
                    onClick={handleCreateWorkOrder}
                  >
                    Create Work Order
                  </BusyButton>
                  )}
                </div>
                <button
                  type="button"
                  className="btn danger"
                  onClick={() => handleDeleteCase(selected)}
                >
                  Delete
                </button>
              </div>
            </form>

            {novOn && showNov && (
              <form
                onSubmit={handleIssueNov}
                style={{
                  background: '#fef2f2',
                  border: '1px solid #fecaca',
                  borderRadius: 8,
                  padding: 10,
                  display: 'grid',
                  gap: 8,
                }}
              >
                <strong>Issue Notice of Violation</strong>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(180px, 100%), 1fr))', gap: 8 }}>
                  <label>
                    <div className="muted" style={{ fontSize: 12 }}>Issuing Official (required)</div>
                    <input
                      className="input"
                      required
                      data-field="issuing_official"
                    value={novForm.issuing_official}
                      onChange={(e) => setNovForm({ ...novForm, issuing_official: e.target.value })}
                    />
                  </label>
                  <label>
                    <div className="muted" style={{ fontSize: 12 }}>Date of Violation (required)</div>
                    <input
                      type="date"
                      className="input"
                      required
                      max={todayIso()}
                      data-field="violation_datetime"
                      value={novForm.violation_date}
                      onChange={(e) => setNovForm({ ...novForm, violation_date: e.target.value })}
                    />
                  </label>
                  <label>
                    <div className="muted" style={{ fontSize: 12 }}>Time of Violation (if known)</div>
                    <input
                      type="time"
                      className="input"
                      value={novForm.violation_time}
                      onChange={(e) => setNovForm({ ...novForm, violation_time: e.target.value })}
                    />
                  </label>
                  <label>
                    <div className="muted" style={{ fontSize: 12 }}>Compliance Deadline (≤ 60 days) (required)</div>
                    <input
                      type="date"
                      className="input"
                      required
                      data-field="compliance_deadline"
                    value={novForm.compliance_deadline}
                      onChange={(e) => setNovForm({ ...novForm, compliance_deadline: e.target.value })}
                    />
                  </label>
                </div>
                <label>
                  <div className="muted" style={{ fontSize: 12 }}>Required Compliance Action (required)</div>
                  <textarea
                    className="input"
                    rows={2}
                    required
                    data-field="required_action"
                    value={novForm.required_action}
                    onChange={(e) => setNovForm({ ...novForm, required_action: e.target.value })}
                  />
                </label>
                <BusyButton type="submit" className="btn danger" busy={issuingNov}>
                  {issuingNov ? 'Issuing…' : 'Confirm & Issue Notice of Violation'}
                </BusyButton>
                <FormError error={errors.nov} />
              </form>
            )}

            <details open={(selected.reinspections || []).length > 0} style={{ borderTop: '1px solid #e5e7eb', paddingTop: 10 }}>
              <summary style={{ cursor: 'pointer', fontWeight: 700, fontSize: 13, marginBottom: 8 }}>
                Field Inspections &amp; Reinspections ({(selected.reinspections || []).length})
              </summary>
              <div style={{ display: 'grid', gap: 8 }}>
              <form
                style={{ display: 'flex', gap: 6, flexWrap: 'wrap', alignItems: 'center' }}
                onSubmit={async (e) => {
                  e.preventDefault();
                  if (savingReinsp) return;
                  setSavingReinsp(true);
                  setError('reinsp', null);
                  try {
                    const updated = await api(`/api/complaints/${selected.id}/reinspections`, {
                      method: 'POST',
                      body: JSON.stringify(reinspForm),
                    });
                    if (selectedIdRef.current === updated.id) {
                      applyCase(updated);
                      setReinspForm(emptyReinspection(me));
                    }
                    showToast('Reinspection recorded', 'ok');
                    await loadAll();
                  } catch (err) {
                    setError('reinsp', err);
                  } finally {
                    setSavingReinsp(false);
                  }
                }}
              >
                <input
                  aria-label={reinspForm.outcome === 'extended' ? 'New compliance deadline (required)' : 'Inspect date'}
                  title={reinspForm.outcome === 'extended' ? 'New compliance deadline (required)' : 'Inspect date'}
                  type="date"
                  required={reinspForm.outcome === 'extended'}
                  className="input"
                  style={{ width: 'auto' }}
                  data-field="inspect_date"
                    value={reinspForm.inspect_date}
                  onChange={(e) => setReinspForm({ ...reinspForm, inspect_date: e.target.value })}
                />
                <select aria-label="Outcome"
                  className="input"
                  style={{ width: 'auto' }}
                  data-field="outcome"
                    value={reinspForm.outcome}
                  onChange={(e) => setReinspForm({ ...reinspForm, outcome: e.target.value })}
                >
                  <option value="scheduled">Scheduled Reinspection</option>
                  <option value="in_compliance">In Compliance</option>
                  <option value="non_compliant">Still Non-Compliant</option>
                  <option value="extended">Deadline Extended</option>
                </select>
                <input aria-label="Field observations / notes"
                  className="input"
                  style={{ flex: '1 1 160px' }}
                  placeholder="Field observations / notes..."
                  data-field="notes"
                    value={reinspForm.notes}
                  onChange={(e) => setReinspForm({ ...reinspForm, notes: e.target.value })}
                />
                {reinspForm.outcome === 'in_compliance' && (
                  <label style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontSize: 12 }}>
                    <input
                      type="checkbox"
                      checked={reinspForm.resolve_if_compliant}
                      onChange={(e) => setReinspForm({ ...reinspForm, resolve_if_compliant: e.target.checked })}
                    />
                    <span>Resolve case</span>
                  </label>
                )}
                {reinspForm.outcome === 'extended' && (
                  <span className="muted" style={{ fontSize: 12 }}>
                    The date is the new deadline (current: {selected.nov_compliance_deadline || selected.reinspection_date || 'none'}).
                  </span>
                )}
                <BusyButton type="submit" className="btn sm primary" busy={savingReinsp}>Log</BusyButton>
                <FormError error={errors.reinsp} />
              </form>
              {(selected.reinspections || []).length > 0 && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                  {selected.reinspections.map((ri) => (
                    <div key={ri.id} style={{ fontSize: 12, padding: '4px 8px', background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 4, display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                      <span>
                        <strong>{ri.outcome === 'extended' ? 'New deadline ' : ''}{formatDateOnly(ri.inspect_date, 'TBD')}</strong> · <span className="badge draft">{ri.outcome.replace('_', ' ')}</span> ({ri.inspector})
                        {ri.notes ? ` — ${ri.notes}` : ''}
                      </span>
                      <button
                        type="button"
                        className="btn sm danger"
                        aria-label={`Remove reinspection on ${formatDateOnly(ri.inspect_date, 'TBD')}`}
                        data-focus-group="reinspection"
                        onClick={async (e) => {
                          const restore = holdFocus(e.currentTarget);
                          if (!(await confirmAction({ message: `Remove the reinspection on ${formatDateOnly(ri.inspect_date, 'TBD')}?`, confirmLabel: 'Remove', danger: true }))) return;
                          const updated = await api(`/api/complaints/${selected.id}/reinspections/${ri.id}`, { method: 'DELETE' });
                          applyCase(updated);
                          await loadAll();
                          announce('Reinspection removed');
                          restore();
                        }}
                      >
                        ×
                      </button>
                    </div>
                  ))}
                </div>
              )}
              </div>
            </details>

            <details open={(selected.documents || []).length > 0} style={{ borderTop: '1px solid #e5e7eb', paddingTop: 10 }}>
              <summary style={{ cursor: 'pointer', fontWeight: 700, fontSize: 13, marginBottom: 8 }}>
                Attachments ({(selected.documents || []).length})
              </summary>
              <div style={{ display: 'grid', gap: 8 }}>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
                <select aria-label="Document category"
                  className="input"
                  style={{ width: 'auto' }}
                  value={docCategory}
                  onChange={(e) => setDocCategory(e.target.value)}
                >
                  <option value="investigation_report">Investigation Report</option>
                  <option value="notice_of_violation">Notice of Violation</option>
                  <option value="evidence">Evidence / Photo</option>
                  <option value="correspondence">Correspondence</option>
                  <option value="other">Other</option>
                </select>
                <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 13, cursor: 'pointer' }}>
                  <input
                    type="checkbox"
                    style={{ width: 'auto', flexShrink: 0 }}
                    checked={docConfidential}
                    onChange={(e) => setDocConfidential(e.target.checked)}
                  />
                  <span>Confidential (exclude from public log)</span>
                </label>
                <input aria-label="Upload complaint supporting documents"
                  type="file"
                  multiple
                  aria-disabled={uploading || undefined}
                  onClick={(e) => { if (uploading) e.preventDefault(); }}
                  onChange={(e) => {
                    handleUploadDoc(e.target.files);
                    e.target.value = '';
                  }}
                />
              </div>
              {selected.restricted_document_count > 0 && (
                <p className="muted" style={{ margin: 0, fontSize: 13 }}>
                  {selected.restricted_document_count} confidential attachment(s) are hidden. Opening them requires
                  permission to view confidential complainant data.
                </p>
              )}
              {(selected.documents || []).map((d) => (
                <div key={d.id} style={{ fontSize: 13 }}>
                  <a href={`/api/complaints/documents/${d.id}/download`} target="_blank" rel="noreferrer">
                    {d.filename}
                  <span className="sr-only"> (opens in new tab)</span></a>{' '}
                  <span className="muted">
                    ({d.doc_category}, {formatSize(d.size_bytes)})
                  </span>
                  <DocStatusBadges doc={d} />
                  <span className="actions" style={{ display: 'inline-flex', marginLeft: 6 }}>
                    {(d.is_confidential || d.pending_review) && (
                      <button type="button" className="btn sm" aria-label={`Make public: ${d.filename}`} onClick={() => handleDocVisibility(d, false)}>
                        Make Public
                      </button>
                    )}
                    {(!d.is_confidential || d.pending_review) && (
                      <button type="button" className="btn sm" aria-label={`Make confidential: ${d.filename}`} onClick={() => handleDocVisibility(d, true)}>
                        Make Confidential
                      </button>
                    )}
                    <button type="button" className="btn sm danger" aria-label={`Delete document ${d.filename}`} data-focus-group="complaint-doc" onClick={() => handleDeleteDoc(d)}>
                      Delete
                    </button>
                  </span>
                </div>
              ))}
              </div>
            </details>

            <details open={(selected.messages || []).length > 0} style={{ borderTop: '1px solid #e5e7eb', paddingTop: 10 }}>
              <summary style={{ cursor: 'pointer', fontWeight: 700, fontSize: 13, marginBottom: 8 }}>
                Messages &amp; Resident Updates ({(selected.messages || []).length})
              </summary>
              <div style={{ display: 'grid', gap: 8 }}>
              {(selected.messages || []).map((m) => (
                <div
                  key={m.id}
                  style={{
                    background: m.is_internal ? '#fef3c7' : '#f8fafc',
                    border: '1px solid #e2e8f0',
                    borderRadius: 6,
                    padding: '6px 10px',
                    fontSize: 13,
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 2 }}>
                    <strong>{m.sender_username} {m.is_internal ? '(Internal Note)' : ''}</strong>
                    <span className="muted" style={{ fontSize: 11 }}>{formatDate(m.created_at)}</span>
                  </div>
                  <div style={{ whiteSpace: 'pre-wrap' }}>{m.body}</div>
                </div>
              ))}
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  if (!msgText.trim()) return;
                  setSendingMsg(true);
                  setError('msg', null);
                  try {
                    const updated = await api(`/api/complaints/${selected.id}/messages`, {
                      method: 'POST',
                      body: JSON.stringify({ body: msgText.trim(), is_internal: msgInternal }),
                    });
                    if (selectedIdRef.current === updated.id) {
                      applyCase(updated);
                      setMsgText('');
                      setMsgInternal(false);
                    }
                    showToast(msgInternal ? 'Internal note added' : 'Message sent', 'ok');
                    await loadAll();
                  } catch (err) {
                    setError('msg', err);
                  } finally {
                    setSendingMsg(false);
                  }
                }}
                style={{ display: 'grid', gap: 6 }}
              >
                <textarea aria-label="Write an update for the complainant or an internal staff note"
                  rows={2}
                  placeholder="Write an update for the complainant or an internal staff note..."
                  data-field="body"
                    value={msgText}
                  onChange={(e) => setMsgText(e.target.value)}
                />
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
                  <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 13 }}>
                    <input
                      type="checkbox"
                      style={{ width: 'auto' }}
                      checked={msgInternal}
                      onChange={(e) => setMsgInternal(e.target.checked)}
                    />
                    <span>Internal note (hidden from resident &amp; public)</span>
                  </label>
                  <BusyButton type="submit" className="btn sm primary" busy={sendingMsg}>
                    {sendingMsg ? 'Sending...' : 'Send Message'}
                  </BusyButton>
                </div>
                <FormError error={errors.msg} />
              </form>
              </div>
            </details>
          </div>
        )}
      </div>
      </>
      )}

      {editingWo && (
        <ModalDialog
          ariaLabelledBy="edit-wo-title"
          onClose={() => { if (!savingWo) { setEditingWo(null); setError('wo', null); } }}
          className="modal-backdrop"
        >
          <div className="modal-card md">
            <ModalHeader id="edit-wo-title" onClose={() => { if (!savingWo) { setEditingWo(null); setError('wo', null); } }}>Edit Work Order — {editingWo.work_order_number}</ModalHeader>
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                setSavingWo(true);
                setError('wo', null);
                try {
                  const original = woList.find((x) => x.id === editingWo.id) || {};
                  const updated = await api(`/api/complaints/work-orders/${editingWo.id}`, {
                    method: 'PATCH',
                    body: JSON.stringify(editedFields(workOrderToForm(original), editingWo)),
                  });
                  setWoList((prev) => prev.map((x) => (x.id === editingWo.id ? updated : x)));
                  setEditingWo(null);
                  showToast('Work order details saved', 'ok');
                } catch (err) {
                  setError('wo', err);
                } finally {
                  setSavingWo(false);
                }
              }}
              style={{ display: 'grid', gap: '.7rem' }}
            >
              <div className="row">
                <div className="field" style={{ flex: 1, minWidth: 160 }}>
                  <label htmlFor="wo-edit-crew">Assigned Crew</label>
                  <input id="wo-edit-crew" value={editingWo.assigned_crew} onChange={(e) => { const { value } = e.target; setEditingWo((f) => ({ ...f, assigned_crew: value })); }} />
                </div>
                <div className="field" style={{ minWidth: 140 }}>
                  <label htmlFor="wo-edit-prio">Priority</label>
                  <select id="wo-edit-prio" value={editingWo.priority} onChange={(e) => { const { value } = e.target; setEditingWo((f) => ({ ...f, priority: value })); }}>
                    <option value="low">Low</option>
                    <option value="normal">Normal</option>
                    <option value="high">High</option>
                    <option value="emergency">Emergency</option>
                  </select>
                </div>
              </div>
              <div className="row">
                <div className="field" style={{ flex: 1, minWidth: 160 }}>
                  <label htmlFor="wo-edit-asset">Asset ID (optional)</label>
                  <input id="wo-edit-asset" value={editingWo.asset_id} onChange={(e) => { const { value } = e.target; setEditingWo((f) => ({ ...f, asset_id: value })); }} />
                </div>
                <div className="field" style={{ flex: 1, minWidth: 160 }}>
                  <label htmlFor="wo-edit-cost">Estimated Cost (optional)</label>
                  <input id="wo-edit-cost" value={editingWo.estimated_cost} onChange={(e) => { const { value } = e.target; setEditingWo((f) => ({ ...f, estimated_cost: value })); }} />
                </div>
              </div>
              <div className="field">
                <label htmlFor="wo-edit-notes">Completion / Staff Notes</label>
                <textarea id="wo-edit-notes" rows={3} value={editingWo.completion_notes} onChange={(e) => { const { value } = e.target; setEditingWo((f) => ({ ...f, completion_notes: value })); }} />
              </div>
              <FormError error={errors.wo} fields={{ assigned_crew: 'wo-edit-crew', priority: 'wo-edit-prio', asset_id: 'wo-edit-asset', estimated_cost: 'wo-edit-cost', completion_notes: 'wo-edit-notes' }} />
              <div className="actions" style={{ justifyContent: 'flex-end' }}>
                <BusyButton type="button" className="btn" busy={savingWo} onClick={() => { setEditingWo(null); setError('wo', null); }}>Cancel</BusyButton>
                <BusyButton type="submit" className="btn primary" busy={savingWo}>{savingWo ? 'Saving…' : 'Save Details'}</BusyButton>
              </div>
            </form>
          </div>
        </ModalDialog>
      )}
    </div>
  );
}

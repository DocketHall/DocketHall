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

import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import DataTable from '../../core/DataTable.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { handleTabListKeyDown } from '../../core/a11y.js';
import { api, formatDate, formatTime12h, todayIso, toTimeInputValue, formatDateOnly } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';
import AgendaQuickGuideModal from './AgendaQuickGuideModal.jsx';
import BacklogPage, { isAgendaFinalized } from './BacklogPage.jsx';
import { useFeature } from '../../core/features.js';
import LoadError from '../../core/LoadError.jsx';
import { confirmCategoryChange } from './agendaStatus.js';
import { useUrlTab } from '../../core/useUrlTab.js';
import Pagination, { usePagination } from '../../core/Pagination.jsx';
import { announce } from '../../core/announce.js';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import { usePageTitle } from '../../core/pageTitle.js';
import { focusElement } from '../../core/useViewFocus.js';
import { holdFocus } from '../../core/holdFocus.js';
import { agendaReturn } from './agendaReturn.js';
import ActionMenu from '../../core/ActionMenu.jsx';
import RowActions from '../../core/RowActions.jsx';
import { fetchAllPages } from '../../core/fetchAllPages.js';

const AGENDA_LIST_TABS = ['agendas', 'queue', 'create'];

function PaginatedAgendaSection({ sec, categories, onNavigate, onStatusChange, onReloadAll, showToast }) {
  const pg = usePagination(sec.rows, 25);
  const [busy, setBusy] = useState(false);
  const runOnce = async (action) => {
    if (busy) return;
    setBusy(true);
    try {
      await action();
    } catch (err) {
      showToast(err.message, 'error');
    } finally {
      setBusy(false);
    }
  };
  return (
    <div style={{ marginBottom: '1.25rem' }}>
      <h2 style={{ marginBottom: '.5rem' }}>{sec.name} ({sec.rows.length})</h2>
      {!sec.rows.length ? (
        <p className="muted" style={{ marginTop: 0 }}>No agendas in this category.</p>
      ) : (
        <>
          <div role="region" tabIndex={0} aria-label={sec.name} style={{ overflowX: 'auto' }}>
          <DataTable aria-label={sec.name}>
            <thead>
              <tr><th scope="col">Title</th><th scope="col">Body</th><th scope="col">Date</th><th scope="col">Time</th><th scope="col">Items</th><th scope="col">Updated</th><th scope="col">Actions</th></tr>
            </thead>
            <tbody>
              {pg.pageItems.map(a => {
                const catNames = categories.map(c => c.name);
                if (a.status && !catNames.includes(a.status)) catNames.unshift(a.status);
                return (
                  <tr key={a.id}>
                    <td>
                      <button type="button" className="link-btn" data-focus-key={`agenda-title-${a.id}`} onClick={() => onNavigate(`#agendas/${a.id}`)}>
                        {a.title}
                      </button>
                    </td>
                    <td>{a.body || '—'}</td>
                    <td>{formatDateOnly(a.meeting_date, '—')}</td>
                    <td>{a.meeting_time ? formatTime12h(a.meeting_time) : '—'}</td>
                    <td>{a.item_count}</td>
                    <td className="muted">{formatDate(a.updated_at)}</td>
                    <td>
                      <div className="actions">
                        <button type="button" className="btn sm primary" aria-label={`Open agenda ${a.title}`} data-focus-key={`agenda-open-${a.id}`} onClick={() => onNavigate(`#agendas/${a.id}`)}>Open</button>
                        <select
                          className="btn sm"
                          style={{ width: 'auto' }}
                          aria-label={`Category for ${a.title}`}
                          title="Saves when changed"
                          data-focus-key={`agenda-category-${a.id}`}
                          value={a.status || ''}
                          onChange={(e) => onStatusChange(a, e.target.value)}
                        >
                          <option value="">(No Category)</option>
                          {catNames.map(cn => <option key={cn} value={cn}>{cn}</option>)}
                        </select>
                        <ActionMenu
                          label={`More actions for agenda ${a.title}`}
                          focusGroup="agenda-remove"
                          items={[
                            {
                              label: 'Clone',
                              ariaLabel: `Clone agenda ${a.title}`,
                              disabled: busy,
                              onClick: () => runOnce(async () => {
                                const cloned = await api(`/api/agendas/${a.id}/clone`, { method: 'POST' });
                                onNavigate(`#agendas/${cloned.id}`);
                              }),
                            },
                            {
                              label: 'Delete',
                              ariaLabel: `Delete agenda ${a.title}`,
                              danger: true,
                              disabled: busy,
                              onClick: () => runOnce(async () => {
                                const restore = holdFocus();
                                if (!(await confirmAction(`Delete agenda "${a.title}"? Unique items will be moved to the Backlog; duplicate/template items will be deleted.`))) return;
                                const res = await api(`/api/agendas/${a.id}`, { method: 'DELETE' });
                                if (res?.moved_to_backlog > 0) {
                                  showToast(`Removed agenda; moved ${res.moved_to_backlog} unique item(s) to Backlog folder "${res.folder}"`, 'ok');
                                } else {
                                  showToast('Agenda removed', 'ok');
                                }
                                await onReloadAll();
                                restore();
                              }),
                            },
                          ]}
                        />
                      </div>
                    </td>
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
        </>
      )}
    </div>
  );
}

function SubmissionRow({ sub, agendas, categories = [], onReloadAll, onReloadSubs }) {
  const showToast = useToast();
  const editableAgendas = agendas.filter(a => !isAgendaFinalized(a, categories));
  const councilAgendas = editableAgendas.filter(a => (a.body || '').toLowerCase().includes('council'));
  const targetOptions = councilAgendas.length ? councilAgendas : editableAgendas;

  // The requested agenda may have been finalized since; then it is no longer in the list.
  let defaultSel = targetOptions.some(a => a.id === sub.target_agenda_id) ? String(sub.target_agenda_id) : '';
  if (!defaultSel && sub.target_date) {
    const m = targetOptions.find(a => a.meeting_date === sub.target_date);
    if (m) defaultSel = String(m.id);
  }
  if (!defaultSel) defaultSel = targetOptions.length ? String(targetOptions[0].id) : '__new__';

  const [chosenAgenda, setSelAgenda] = useState(defaultSel);
  const selAgenda = chosenAgenda === '__new__' || targetOptions.some(a => String(a.id) === chosenAgenda) ? chosenAgenda : defaultSel;
  const [newTitle, setNewTitle] = useState('Regular Meeting');
  const [newDate, setNewDate] = useState(sub.target_date || '');
  const [busy, setBusy] = useState(false);

  /** Accept or decline removes the pressed button (often the whole row). */
  const runSubmission = async (action) => {
    const restore = holdFocus();
    setBusy(true);
    try {
      await action();
    } catch (err) {
      showToast(err.message, 'error');
    } finally {
      setBusy(false);
      restore();
    }
  };

  const subDocs = Array.isArray(sub.documents) ? sub.documents : [];
  const meta = [
    sub.section,
    sub.description,
    sub.recommended_motion && `Motion: ${sub.recommended_motion}`,
    sub.fiscal_impact && `Fiscal: ${sub.fiscal_impact}`,
  ].filter(Boolean);

  const targetText = sub.target_agenda_title
    ? (sub.target_agenda_date ? `${sub.target_agenda_title} (${formatDateOnly(sub.target_agenda_date)})` : sub.target_agenda_title)
    : ([sub.target_date, sub.target_note].filter(Boolean).length
        ? `Some future agenda · ${[sub.target_date, sub.target_note].filter(Boolean).join(' · ')}`
        : 'Some future agenda');

  return (
    <tr>
      <td>
        <div style={{ fontWeight: 600 }}>{sub.title}</div>
        {meta.length > 0 && <div className="muted" style={{ fontSize: '.82rem' }}>{meta.join(' · ')}</div>}
        {subDocs.length > 0 && (
          <div className="muted" style={{ fontSize: '.82rem' }}>
            Attachments: {subDocs.map(d => `${d.filename}${d.approval_status === 'pending' ? ' (pending approval)' : ''}`).join(', ')}
          </div>
        )}
      </td>
      <td className="muted">{sub.submitted_username || '—'}</td>
      <td className="muted">{targetText}</td>
      <td>
        {sub.status === 'accepted' ? (
          <span className="muted">
            {sub.accepted_agenda_title
              ? `On ${sub.accepted_agenda_title}${sub.accepted_agenda_date ? ` (${formatDateOnly(sub.accepted_agenda_date)})` : ''}`
              : 'Already on agenda'}
          </span>
        ) : (
          <>
            <select aria-label={`Assign agenda for ${sub.title}`} style={{ width: '100%', minWidth: '200px' }} value={selAgenda} onChange={(e) => setSelAgenda(e.target.value)}>
              {targetOptions.map(a => (
                <option key={a.id} value={a.id}>{a.title}{a.meeting_date ? ` (${a.meeting_date})` : ''}</option>
              ))}
              <option value="__new__">+ Create new council agenda…</option>
            </select>
            {selAgenda === '__new__' && (
              <div style={{ marginTop: '.4rem', display: 'flex', gap: '.35rem' }}>
                <label className="labelled-field">
                  <span>New agenda title</span>
                  <input aria-label={`New agenda title for ${sub.title}`} placeholder="New agenda title" value={newTitle} onChange={(e) => setNewTitle(e.target.value)} />
                </label>
                <input aria-label={`New agenda date for ${sub.title}`} type="date" value={newDate} onChange={(e) => setNewDate(e.target.value)} />
              </div>
            )}
          </>
        )}
      </td>
      <td>
        <RowActions label={`More actions for proposal ${sub.title}`} focusGroup="submission-action">
          {sub.status === 'accepted' ? (
            subDocs.filter(d => d.approval_status === 'pending').map(d => (
              <React.Fragment key={d.id}>
                <BusyButton
                  type="button"
                  className="btn sm primary"
                  busy={busy}
                  data-focus-group="submission-action"
                  onClick={() => runSubmission(async () => {
                    await api(`/api/agendas/council/submissions/${sub.id}/documents/${d.id}/approve`, { method: 'POST' });
                    showToast(`Approved "${d.filename}"`, 'ok');
                    await onReloadAll();
                  })}
                >
                  Approve {d.filename}
                </BusyButton>
                <BusyButton
                  type="button"
                  className="btn sm danger"
                  busy={busy}
                  data-focus-group="submission-decline"
                  onClick={() => runSubmission(async () => {
                    if (!(await confirmAction({ message: `Decline the attachment "${d.filename}"?`, confirmLabel: 'Decline', danger: true }))) return;
                    await api(`/api/agendas/council/submissions/${sub.id}/documents/${d.id}/decline`, { method: 'POST' });
                    showToast(`Declined "${d.filename}"`, 'ok');
                    await onReloadSubs();
                  })}
                >
                  Decline {d.filename}
                </BusyButton>
              </React.Fragment>
            ))
          ) : (
            <>
              <BusyButton
                type="button"
                className="btn sm primary"
                aria-label={`Accept & Add: ${sub.title}`}
                busy={busy}
                data-focus-group="submission-action"
                onClick={() => runSubmission(async () => {
                  const payload = selAgenda === '__new__'
                    ? { new_agenda_title: newTitle.trim(), new_agenda_date: newDate || null }
                    : { agenda_id: Number(selAgenda) };
                  await api(`/api/agendas/council/submissions/${sub.id}/accept`, {
                    method: 'POST',
                    body: JSON.stringify(payload),
                  });
                  showToast(`Added "${sub.title}" to agenda`, 'ok');
                  await onReloadAll();
                })}
              >
                Accept &amp; Add
              </BusyButton>
              <BusyButton
                type="button"
                className="btn sm danger"
                aria-label={`Decline ${sub.title}`}
                busy={busy}
                data-focus-group="submission-decline"
                onClick={() => runSubmission(async () => {
                  if (!(await confirmAction({ message: `Decline the proposal "${sub.title}"?`, confirmLabel: 'Decline', danger: true }))) return;
                  await api(`/api/agendas/council/submissions/${sub.id}/decline`, {
                    method: 'POST',
                    body: JSON.stringify({ review_note: '' }),
                  });
                  showToast(`Declined "${sub.title}"`, 'ok');
                  await onReloadSubs();
                })}
              >
                Decline
              </BusyButton>
            </>
          )}
        </RowActions>
      </td>
    </tr>
  );
}

export default function AgendasListPage({ onNavigate, onBacklogCount, initialTab = 'agendas' }) {
  const [agendas, setAgendas] = useState([]);
  const [bodies, setBodies] = useState([]);
  const [categories, setCategories] = useState([
    { name: 'In-Progress Agendas', warn_on_leave: false },
    { name: 'Finalized Agendas', warn_on_leave: true },
  ]);
  const [templates, setTemplates] = useState([]);
  const [submissions, setSubmissions] = useState([]);
  const [dueBacklogCount, setDueBacklogCount] = useState(0);

  const [title, setTitle] = useState('');
  const [body, setBody] = useState('');
  const [meetingDate, setMeetingDate] = useState('');
  const [quickStartDismissed, setQuickStartDismissed] = useState(() => {
    try { return localStorage.getItem('dockethall.agendasQuickStartDismissed') === '1'; } catch { return false; }
  });
  const [guideOpen, setGuideOpen] = useState(false);
  const [meetingTime, setMeetingTime] = useState('');
  const [templateId, setTemplateId] = useState('');
  const [formErr, setFormErr] = useState(null);
  const [statusErr, setStatusErr] = useState(null);
  const [creating, setCreating] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [loadErr, setLoadErr] = useState('');
  const [subsErr, setSubsErr] = useState('');
  const [notice, setNotice] = useState({ hours: 72, time: '' });

  const backlogOn = useFeature('agendas', 'backlog');
  const proposalsOn = useFeature('agendas', 'council_submissions');
  const queueOn = backlogOn || proposalsOn;
  const queueLabel = backlogOn && proposalsOn ? 'Backlog & Proposals' : backlogOn ? 'Backlog' : 'Council Proposals';
  const tabs = useMemo(() => AGENDA_LIST_TABS.filter((t) => t !== 'queue' || queueOn), [queueOn]);
  const [tab, setTab] = useUrlTab('agendas', tabs, 'agendas', initialTab);
  const [stageFilter, setStageFilter] = useState('all');
  const [search, setSearch] = useState('');
  const [selectedBodies, setSelectedBodies] = useState([]);
  const [selectedCats, setSelectedCats] = useState([]);
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const showToast = useToast();

  const loadSubs = useCallback(async () => {
    if (!proposalsOn) return;
    try {
      const subs = await api('/api/agendas/council/submissions');
      setSubmissions(Array.isArray(subs) ? subs : []);
      setSubsErr('');
    } catch (err) {
      setSubsErr(err.message || 'Proposals could not be loaded.');
    }
  }, [proposalsOn]);

  const loadAll = useCallback(async () => {
    const [ags, prefs, tpls, backlog] = await Promise.all([
      fetchAllPages('/api/agendas', { firstPageBare: true }),
      api('/api/agendas/preferences'),
      api('/api/agendas/templates'),
      backlogOn ? fetchAllPages('/api/agendas/backlog', { firstPageBare: true }) : Promise.resolve([]),
    ]);
    const list = Array.isArray(ags) ? ags : [];
    setAgendas(list);
    const bList = Array.isArray(prefs.bodies) ? prefs.bodies : [];
    setBodies(bList);
    setBody(prev => (prev && bList.includes(prev) ? prev : (bList[0] || '')));
    const cats = Array.isArray(prefs.categories) && prefs.categories.length
      ? prefs.categories.map(c => ({ name: c.name, warn_on_leave: !!c.warn_on_leave }))
      : [
          { name: 'In-Progress Agendas', warn_on_leave: false },
          { name: 'Finalized Agendas', warn_on_leave: true },
        ];
    setCategories(cats);
    setNotice({ hours: Number(prefs.posting_notice_hours ?? 72), time: prefs.meeting_time || '' });
    if (prefs.meeting_time) {
      setMeetingTime(prev => prev || toTimeInputValue(prefs.meeting_time));
    }
    setTemplates(Array.isArray(tpls) ? tpls : []);

    const bl = Array.isArray(backlog) ? backlog : [];
    onBacklogCount?.(bl);
    const today = todayIso();
    setDueBacklogCount(bl.filter(b => b.todo_status !== 'done' && b.target_date && b.target_date <= today).length);

    setLoaded(true);
    setLoadErr('');

    await loadSubs();
  }, [loadSubs, backlogOn, onBacklogCount]);

  const loadFirst = useCallback(() => loadAll().catch((e) => setLoadErr(e.message || 'Agendas could not be loaded.')), [loadAll]);

  useEffect(() => {
    loadFirst();
  }, [loadFirst]);

  useEffect(() => {
    const onAiAction = () => loadAll().catch(() => {}); // a background refresh: what is on screen stays
    window.addEventListener('dockethall:ai-action', onAiAction);
    return () => window.removeEventListener('dockethall:ai-action', onAiAction);
  }, [loadAll]);

  const bodyFilterChoices = useMemo(() => {
    const s = new Set(bodies);
    for (const a of agendas) if (a.body) s.add(a.body);
    return Array.from(s);
  }, [bodies, agendas]);

  const catFilterChoices = useMemo(() => {
    const s = new Set(categories.map(c => c.name));
    for (const a of agendas) if (a.status) s.add(a.status);
    return Array.from(s);
  }, [categories, agendas]);

  const filteredAgendas = useMemo(() => {
    const q = search.trim().toLowerCase();
    return agendas.filter(a => {
      if (stageFilter === 'finalized' && !isAgendaFinalized(a, categories)) return false;
      if (stageFilter === 'in_progress' && isAgendaFinalized(a, categories)) return false;
      if (q && !(a.title || '').toLowerCase().includes(q) && !(a.body || '').toLowerCase().includes(q)) return false;
      if (selectedBodies.length && !selectedBodies.includes(a.body || '')) return false;
      if (selectedCats.length && !selectedCats.includes(a.status || '')) return false;
      if (dateFrom && (!a.meeting_date || a.meeting_date < dateFrom)) return false;
      if (dateTo && (!a.meeting_date || a.meeting_date > dateTo)) return false;
      return true;
    });
  }, [agendas, categories, stageFilter, search, selectedBodies, selectedCats, dateFrom, dateTo]);

  const groupedSections = useMemo(() => {
    const catNames = categories.map(c => c.name);
    const uncategorized = filteredAgendas.filter(a => !a.status || !catNames.includes(a.status));
    const res = categories.map(c => ({
      name: c.name,
      rows: filteredAgendas.filter(a => a.status === c.name),
    }));
    if (uncategorized.length) res.push({ name: 'Uncategorized', rows: uncategorized });
    return res;
  }, [categories, filteredAgendas]);

  const handleCreate = async (e) => {
    e.preventDefault();
    if (creating) return;
    setFormErr(null);
    setCreating(true);
    try {
      const created = await api('/api/agendas', {
        method: 'POST',
        body: JSON.stringify({
          title: title.trim(),
          body,
          meeting_date: meetingDate,
          meeting_time: meetingTime,
          template_id: templateId ? Number(templateId) : null,
        }),
      });
      setTitle('');
      setMeetingDate('');
      setTemplateId('');
      onNavigate(`#agendas/${created.id}`);
    } catch (err) {
      setFormErr(err);
    } finally {
      setCreating(false);
    }
  };

  const handleStatusChange = async (a, nextCat) => {
    setStatusErr(null);
    if (nextCat === a.status) return;
    if (!(await confirmCategoryChange({
      agenda: a, nextStatus: nextCat, categories, noticeHours: notice.hours, defaultMeetingTime: notice.time,
    }))) return;
    try {
      await api(`/api/agendas/${a.id}`, { method: 'PATCH', body: JSON.stringify({ status: nextCat }) });
      const restore = holdFocus();
      await loadAll();
      announce(`${a.title} moved to ${nextCat || 'no category'}`);
      restore();
    } catch (err) {
      setStatusErr(new Error(`${a.title} was not moved. ${err.message}`));
    }
  };

  usePageTitle(tab === 'queue' ? queueLabel : tab === 'create' ? 'New Agenda' : '');

  useEffect(() => {
    if (!loaded || agendaReturn.id === null) return;
    const id = agendaReturn.id;
    agendaReturn.id = null;
    focusElement(document.querySelector(`[data-focus-key="agenda-open-${id}"]`)
      || document.querySelector('#section-agendas h1'));
  }, [loaded]);

  const hasAnyAgenda = agendas.length > 0;
  const hasFinalizedAgenda = agendas.some(a => {
    const cfg = categories.find(c => c.name === a.status);
    return Boolean(cfg?.warn_on_leave || (a.status || '').toLowerCase().startsWith('finalized'));
  });
  const hasTemplate = templates.length > 0;

  return (
    <section id="section-agendas">
      <div className="between" style={{ marginBottom: '.75rem' }}>
        <h1 style={{ margin: 0 }}>{tab === 'queue' ? (backlogOn ? 'Submission Backlog' : queueLabel) : 'Manage Agendas'}</h1>
        <div className="actions">
          <button type="button" className="btn sm" onClick={() => onNavigate('#preferences-agenda')}>
            Boards &amp; Templates
          </button>
          <button type="button" className="btn sm" onClick={() => setGuideOpen(true)}>
            Clerk &amp; Council Quick Guide
          </button>
        </div>
      </div>

      {!quickStartDismissed && (
        <div className="card" style={{ background: 'var(--cd-slate-50)', borderColor: 'var(--cd-blue-200)' }}>
          <div className="between" style={{ marginBottom: '.5rem' }}>
            <div>
              <strong style={{ fontSize: '1rem', color: 'var(--cd-blue-900)' }}>Getting Started with Agenda Management</strong>
              <div className="muted" style={{ fontSize: '.85rem' }}>
                Four quick steps to set up your boards, build packets, and publish to the public.
              </div>
            </div>
            <div className="actions">
              <button type="button" className="btn sm" onClick={() => setGuideOpen(true)}>Open Quick Guide</button>
              <button
                type="button"
                className="btn sm"
                aria-label="Dismiss getting started"
                onClick={(e) => {
                  const restore = holdFocus(e.currentTarget);
                  restore();
                  setQuickStartDismissed(true);
                  try { localStorage.setItem('dockethall.agendasQuickStartDismissed', '1'); } catch { /* ignore */ }
                }}
              >
                Dismiss
              </button>
            </div>
          </div>
          <ol style={{ margin: '.25rem 0 0', paddingLeft: '1.25rem', display: 'grid', gap: '.35rem', fontSize: '.9rem' }}>
            <li>
              <strong>Configure Boards, Sections &amp; Notice Window:</strong> Set your governing bodies, default time, and 72-hour posting notice under{' '}
              <button type="button" className="link-btn" onClick={() => onNavigate('#preferences-agenda')}>Agenda Preferences</button>.
            </li>
            <li>
              {hasAnyAgenda || hasTemplate ? '✓ ' : ''}
              <strong>Create an Agenda (or Starter Template):</strong> Use the <em>New Agenda</em> form below, then click <strong>Save as Template</strong> so future meetings start pre-populated.
            </li>
            <li>
              <strong>Add Items &amp; Supporting PDFs:</strong> Open an agenda to add items and attach backup files.
              {queueOn && (
                <>
                  {' '}Pull {[backlogOn && 'scheduled recurring items', proposalsOn && 'council proposals'].filter(Boolean).join(' and ')} from{' '}
                  <button type="button" className="link-btn" onClick={() => setTab('queue')}>{queueLabel}</button>.
                </>
              )}
            </li>
            <li>
              {hasFinalizedAgenda ? '✓ ' : ''}
              <strong>Finalize to Publish &amp; Record Minutes:</strong> Move the agenda to <strong>Finalized Agendas</strong> to publish packets and alert subscribers, then enter motions and votes in the <strong>Minutes</strong> tab after the meeting.
            </li>
          </ol>
        </div>
      )}

      <AgendaQuickGuideModal open={guideOpen} onClose={() => setGuideOpen(false)} onNavigate={onNavigate} />

      <div className="tabs" role="tablist" aria-label="Agendas filter tabs" onKeyDown={handleTabListKeyDown}>
        <button role="tab" aria-selected={tab === 'agendas'} tabIndex={tab === 'agendas' ? 0 : -1} type="button" className={`btn sm${tab === 'agendas' ? ' active' : ''}`} onClick={() => setTab('agendas')}>
          Agendas ({agendas.length})
        </button>
        {queueOn && (
        <button role="tab" aria-selected={tab === 'queue'} tabIndex={tab === 'queue' ? 0 : -1}
          type="button"
          className={`btn sm${tab === 'queue' ? ' active' : ''}`}
          onClick={() => setTab('queue')}
          style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem' }}
        >
            <span>{queueLabel}</span>
          {(submissions.length + dueBacklogCount) > 0 && (
            <span className="badge" style={{ background: 'var(--cd-amber-100)', color: 'var(--cd-amber-800)' }}>
              {submissions.length + dueBacklogCount}
            </span>
          )}
        </button>
        )}
        <button role="tab" aria-selected={tab === 'create'} tabIndex={tab === 'create' ? 0 : -1} type="button" className={`btn sm${tab === 'create' ? ' active' : ''}`} onClick={() => setTab('create')}>
          + New Agenda
        </button>
      </div>

      <FormError error={statusErr} />

      {!loaded && (loadErr
        ? <div className="card"><LoadError message={loadErr} onRetry={() => { setLoadErr(''); loadFirst(); }} /></div>
        : <div className="card muted" role="status">Loading agendas…</div>)}

      {loaded && tab === 'queue' && (
        <>
          {proposalsOn && (
          <div className="card">
            <div className="between" style={{ marginBottom: '.65rem', flexWrap: 'wrap', gap: '.5rem' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '.5rem' }}>
                <h2 style={{ margin: 0 }}>Council &amp; Staff Proposals</h2>
                <span className="badge draft">{submissions.length} pending</span>
              </div>
              <button type="button" className="btn sm" onClick={() => onNavigate('#council')}>
                + Submit Proposal
              </button>
            </div>
            {subsErr ? (
              <LoadError message={subsErr} onRetry={loadSubs} />
            ) : submissions.length === 0 ? (
              <EmptyState>No pending council or staff proposals.</EmptyState>
            ) : (
              <div role="region" tabIndex={0} aria-label="Council & Staff Proposals" style={{ overflowX: 'auto' }}>
              <DataTable aria-label="Council & Staff Proposals">
                <thead>
                  <tr><th scope="col">Submitted Item</th><th scope="col">From</th><th scope="col">Requested</th><th scope="col">Assign to Agenda</th><th scope="col">Actions</th></tr>
                </thead>
                <tbody>
                  {submissions.map(s => (
                    <SubmissionRow key={s.id} sub={s} agendas={agendas} categories={categories} onReloadAll={loadAll} onReloadSubs={loadSubs} />
                  ))}
                </tbody>
              </DataTable>
              </div>
            )}
          </div>
          )}
          {backlogOn && <BacklogPage embedded onNavigate={onNavigate} onBacklogCount={onBacklogCount} onAgendasChanged={loadAll} />}
        </>
      )}

      {loaded && tab === 'create' && (
      <div className="card">
        <div className="between" style={{ marginBottom: '.65rem' }}>
          <h2 style={{ margin: 0 }}>New Agenda</h2>
          <button type="button" className="link-btn" style={{ fontSize: '.86rem' }} onClick={() => onNavigate('#preferences-agenda')}>
            Manage Boards &amp; Templates <span aria-hidden="true">&rarr;</span>
          </button>
        </div>
        <form onSubmit={handleCreate}>
          <div className="row">
            <div className="field" style={{ flex: 2, minWidth: '200px' }}>
              <label htmlFor="agenda-title">Meeting Name (required)</label>
              <input id="agenda-title" required placeholder="e.g. Regular Meeting" value={title} onChange={(e) => setTitle(e.target.value)} />
            </div>
            <div className="field" style={{ flex: 1, minWidth: '170px' }}>
              <label htmlFor="agenda-body">Governing Body (required)</label>
              <select id="agenda-body" required value={body} onChange={(e) => setBody(e.target.value)}>
                {bodies.map(b => <option key={b} value={b}>{b}</option>)}
              </select>
            </div>
            <div className="field">
              <label htmlFor="agenda-date">Meeting Date (required)</label>
              <input id="agenda-date" type="date" required value={meetingDate} onChange={(e) => setMeetingDate(e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="agenda-time">Meeting Time</label>
              <input id="agenda-time" type="time" value={meetingTime} onChange={(e) => setMeetingTime(e.target.value)} />
            </div>
            <div className="field" style={{ flex: 1, minWidth: '170px' }}>
              <label htmlFor="agenda-template">Start From Template</label>
              <select
                id="agenda-template"
                value={templateId}
                onChange={(e) => {
                  const id = e.target.value;
                  setTemplateId(id);
                  const tpl = templates.find(t => String(t.id) === id);
                  if (tpl) {
                    if (tpl.body && bodies.includes(tpl.body)) setBody(tpl.body);
                    if (tpl.meeting_time) setMeetingTime(prev => toTimeInputValue(tpl.meeting_time) || prev);
                  }
                }}
              >
                <option value="">(Blank Agenda)</option>
                {templates.map(t => (
                  <option key={t.id} value={t.id}>{t.name} ({t.item_count} items)</option>
                ))}
              </select>
            </div>
            <BusyButton type="submit" className="btn primary" busy={creating}>Create Agenda</BusyButton>
          </div>
          <FormError error={formErr} fields={{ title: 'agenda-title', body: 'agenda-body', meeting_date: 'agenda-date', meeting_time: 'agenda-time', template_id: 'agenda-template' }} />
        </form>
      </div>
      )}

      {loaded && tab === 'agendas' && (
      <div className="card">
        <p className="muted" style={{ marginTop: 0, fontSize: '.84rem' }}>Changing an agenda&rsquo;s category saves at once.</p>
        <div className="actions" role="group" aria-label="Agenda status filter" style={{ marginBottom: '.85rem', flexWrap: 'wrap' }}>
          <button type="button" aria-pressed={stageFilter === 'all'} className={`category-chip${stageFilter === 'all' ? ' active' : ''}`} onClick={() => setStageFilter('all')}>
            All ({agendas.length})
          </button>
          <button
            type="button"
            aria-pressed={stageFilter === 'in_progress'}
            className={`category-chip${stageFilter === 'in_progress' ? ' active' : ''}`}
            onClick={() => setStageFilter('in_progress')}
          >
            In Progress ({agendas.filter(a => !isAgendaFinalized(a, categories)).length})
          </button>
          <button
            type="button"
            aria-pressed={stageFilter === 'finalized'}
            className={`category-chip${stageFilter === 'finalized' ? ' active' : ''}`}
            onClick={() => setStageFilter('finalized')}
          >
            Finalized ({agendas.filter(a => isAgendaFinalized(a, categories)).length})
          </button>
        </div>
        <div className="row" style={{ marginBottom: '1rem', alignItems: 'flex-end' }}>
          <div className="field" style={{ flex: 1, minWidth: '180px' }}>
            <label htmlFor="filter-agenda-search">Search</label>
            <input id="filter-agenda-search" type="search" placeholder="Filter by title…" value={search} onChange={(e) => setSearch(e.target.value)} />
          </div>
          <div className="field" style={{ minWidth: '175px' }}>
            <label>Body</label>
            <details
              className="multi-filter"
              onBlur={(e) => { if (e.relatedTarget && !e.currentTarget.contains(e.relatedTarget)) e.currentTarget.open = false; }}
              onKeyDown={(e) => { if (e.key === 'Escape' && e.currentTarget.open) { e.currentTarget.open = false; e.currentTarget.querySelector('summary')?.focus(); } }}
            >
              <summary>
                <span>{selectedBodies.length ? `${selectedBodies.length} selected` : 'All Bodies'}</span>
              </summary>
              <div className="multi-filter-menu">
                {bodyFilterChoices.map(b => (
                  <label key={b}>
                    <input
                      type="checkbox"
                      checked={selectedBodies.includes(b)}
                      onChange={(e) => { const { checked } = e.target; setSelectedBodies(prev => (checked ? [...prev, b] : prev.filter(x => x !== b))); }}
                    />
                    <span>{b}</span>
                  </label>
                ))}
              </div>
            </details>
          </div>
          <div className="field" style={{ minWidth: '175px' }}>
            <label>Category</label>
            <details
              className="multi-filter"
              onBlur={(e) => { if (e.relatedTarget && !e.currentTarget.contains(e.relatedTarget)) e.currentTarget.open = false; }}
              onKeyDown={(e) => { if (e.key === 'Escape' && e.currentTarget.open) { e.currentTarget.open = false; e.currentTarget.querySelector('summary')?.focus(); } }}
            >
              <summary>
                <span>{selectedCats.length ? `${selectedCats.length} selected` : 'All Categories'}</span>
              </summary>
              <div className="multi-filter-menu">
                {catFilterChoices.map(c => (
                  <label key={c}>
                    <input
                      type="checkbox"
                      checked={selectedCats.includes(c)}
                      onChange={(e) => { const { checked } = e.target; setSelectedCats(prev => (checked ? [...prev, c] : prev.filter(x => x !== c))); }}
                    />
                    <span>{c}</span>
                  </label>
                ))}
              </div>
            </details>
          </div>
          <div className="field">
            <label htmlFor="filter-agenda-date-from">From Date</label>
            <input id="filter-agenda-date-from" type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor="filter-agenda-date-to">To Date</label>
            <input id="filter-agenda-date-to" type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
          </div>
          <button
            type="button"
            className="btn sm"
            onClick={() => { setStageFilter('all'); setSearch(''); setSelectedBodies([]); setSelectedCats([]); setDateFrom(''); setDateTo(''); }}
          >
            Clear Filters
          </button>
        </div>

        {groupedSections.map(sec => (
          <PaginatedAgendaSection
            key={sec.name}
            sec={sec}
            categories={categories}
            onNavigate={onNavigate}
            onStatusChange={handleStatusChange}
            onReloadAll={loadAll}
            showToast={showToast}
          />
        ))}
      </div>
      )}
    </section>
  );
}

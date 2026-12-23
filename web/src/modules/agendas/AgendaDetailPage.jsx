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

import React, { useCallback, useEffect, useRef, useState } from 'react';
import { handleTabListKeyDown } from '../../core/a11y.js';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { api, categoryBadgeClass, toTimeInputValue, formatDateOnly, formatDate } from '../../core/api.js';
import { InlineEditable } from '../../core/InlineEditable.jsx';
import PdfComplianceButton from '../../core/PdfComplianceButton.jsx';
import { useConfirmDialog, confirmAction } from '../../core/ConfirmDialog.jsx';
import { useToast } from '../../core/toast.jsx';
import { recurrenceLabel } from './BacklogPage.jsx';
import { isAgendaFinalized } from './BacklogPage.jsx';
import { useFeature } from '../../core/features.js';
import AgendaItemsTab from './AgendaItemsTab.jsx';
import AgendaContentsTab from './AgendaContentsTab.jsx';
import AgendaMinutesTab from './AgendaMinutesTab.jsx';
import LiveMeetingTab from './LiveMeetingTab.jsx';
import ImportAgendaDialog from './ImportAgendaDialog.jsx';
import LoadError from '../../core/LoadError.jsx';
import { confirmCategoryChange } from './agendaStatus.js';
import { useRecordEdits } from '../../core/recordForm.js';
import { announce } from '../../core/announce.js';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import { usePageTitle } from '../../core/pageTitle.js';
import { useViewFocus } from '../../core/useViewFocus.js';
import { holdFocus } from '../../core/holdFocus.js';
import { agendaReturn } from './agendaReturn.js';
import { warnPdf } from '../../core/warnPdf.js';
import { fetchAllPages } from '../../core/fetchAllPages.js';

function AgendaCommentsPanel({ agendaId }) {
  const [comments, setComments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadErr, setLoadErr] = useState('');
  const toast = useToast();

  const loadComments = useCallback(async () => {
    setLoading(true);
    setLoadErr('');
    try {
      const list = await api(`/api/agendas/${agendaId}/comments`);
      setComments(Array.isArray(list) ? list : []);
    } catch (e) {
      setLoadErr(e.message || 'Comments could not be loaded.');
    } finally {
      setLoading(false);
    }
  }, [agendaId]);

  useEffect(() => {
    loadComments();
  }, [loadComments]);

  async function setStatus(commentId, status) {
    try {
      await api(`/api/agendas/${agendaId}/comments/${commentId}`, {
        method: 'PATCH',
        body: JSON.stringify({ status }),
      });
      toast(`Comment ${status}`);
      const restore = holdFocus();
      await loadComments();
      restore();
    } catch (e) {
      toast(e.message || 'Update failed', 'error');
    }
  }

  async function removeComment(c) {
    const restore = holdFocus();
    if (!(await confirmAction({
      message: `Delete the public comment by ${c.author_name || c.author_email || 'this resident'}? This cannot be undone. Use Hide to remove it from the public page but keep the record.`,
      confirmLabel: 'Delete Comment',
      danger: true,
    }))) return;
    try {
      await api(`/api/agendas/${agendaId}/comments/${c.id}`, { method: 'DELETE' });
      toast('Comment deleted');
      await loadComments();
      restore();
    } catch (e) {
      toast(e.message || 'Delete failed', 'error');
    }
  }

  return (
    <div className="card" style={{ marginTop: '1rem' }}>
      <div className="between" style={{ marginBottom: '.65rem' }}>
        <h2 style={{ margin: 0, fontSize: '1.05rem' }}>Online Public Comments ({comments.length})</h2>
        <button type="button" className="btn sm" onClick={loadComments}>Refresh</button>
      </div>
      {loading && !comments.length ? (
        <LoadingSkeleton variant="table" label="Loading comments…" />
      ) : loadErr ? (
        <LoadError message={loadErr} onRetry={loadComments} />
      ) : !comments.length ? (
        <EmptyState>No online public comments have been submitted for this meeting.</EmptyState>
      ) : (
        <div style={{ display: 'grid', gap: '.5rem' }}>
          {comments.map((c) => (
            <div key={c.id} style={{ padding: '.65rem .75rem', border: '1px solid var(--cd-slate-200)', borderRadius: 6 }}>
              <div className="between" style={{ gap: '.5rem', flexWrap: 'wrap', marginBottom: '.25rem' }}>
                <div>
                  <strong>{c.author_name || c.author_email || 'Resident'}</strong>
                  {c.author_username && c.author_username !== c.author_name && (
                    <span className="muted" style={{ marginLeft: '.5rem', fontSize: '.84rem' }}>Account: {c.author_username}</span>
                  )}
                  {c.item_title && <span className="muted" style={{ marginLeft: '.5rem', fontSize: '.84rem' }}>Re: {c.item_title}</span>}
                  <span className={`badge ${c.status === 'hidden' ? 'draft' : 'final'}`} style={{ marginLeft: '.5rem' }}>
                    {c.status}
                  </span>
                </div>
                <div className="actions">
                  {c.status === 'approved' ? (
                    <button type="button" className="btn sm" aria-label={`Hide comment by ${c.author_name || c.id}`} data-focus-key={`comment-status-${c.id}`} onClick={() => setStatus(c.id, 'hidden')}>Hide</button>
                  ) : (
                    <button type="button" className="btn sm" aria-label={`Approve comment by ${c.author_name || c.id}`} data-focus-key={`comment-status-${c.id}`} onClick={() => setStatus(c.id, 'approved')}>Approve</button>
                  )}
                  <button type="button" className="btn sm" aria-label={`Delete comment by ${c.author_name || c.id}`} data-focus-group="comment-delete" onClick={() => removeComment(c)}>Delete</button>
                </div>
              </div>
              <div style={{ whiteSpace: 'pre-wrap', fontSize: '.92rem' }}>{c.body}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

/** Remounted per agenda, so a late response or unsaved edit never carries over to another one. */
export default function AgendaDetailPage(props) {
  return <AgendaDetail key={props.agendaId} {...props} />;
}

function AgendaDetail({ agendaId, tab = 'edit', onNavigate, onBacklogCount }) {
  const [agenda, setAgenda] = useState(null);
  const [loadErr, setLoadErr] = useState('');
  const [busy, setBusy] = useState(false);
  const [agendasList, setAgendasList] = useState([]);
  const [configuredBodies, setConfiguredBodies] = useState([]);
  const [configuredSections, setConfiguredSections] = useState([]);
  const [configuredCategories, setConfiguredCategories] = useState([
    { name: 'In-Progress Agendas', warn_on_leave: false },
    { name: 'Finalized Agendas', warn_on_leave: true },
  ]);
  const [defaultMeetingTime, setDefaultMeetingTime] = useState('');
  const [postingNoticeHours, setPostingNoticeHours] = useState(72);
  const [backlogMatches, setBacklogMatches] = useState([]);
  const backlogOn = useFeature('agendas', 'backlog');
  const [popupDismissed, setPopupDismissed] = useState(false);

  const { values: details, changed, setValues: setDetails, markSaved } = useRecordEdits(agendaId, {
    body: agenda?.body || '',
    meeting_date: agenda?.meeting_date || '',
    meeting_time: toTimeInputValue(agenda?.meeting_time),
    media_url: agenda?.media_url || '',
    media_type: agenda?.media_type || '',
    media_transcript: agenda?.media_transcript || '',
    media_captions_confirmed: Boolean(agenda?.media_captions_confirmed),
  });
  const [saveMsg, setSaveMsg] = useState({ text: '', isError: false, error: null });
  const changeCaptions = async (options, done) => {
    setSaveMsg({ text: '', isError: false });
    try {
      setAgenda(await api(`/api/agendas/${agendaId}/captions`, options));
      announce(done);
      setSaveMsg({ text: `${done}.`, isError: false });
    } catch (err) {
      setSaveMsg({ text: err.message, isError: true, error: err });
    }
  };
  const moreBtnRef = useRef(null);
  const headingRef = useViewFocus(agendaId, { ready: Boolean(agenda), focusOnMount: true });
  const stageName = { edit: 'Build and Items', contents: 'Packet and Publish', live: 'Live Clerk Console', minutes: 'Minutes' }[tab] || 'Build and Items';
  usePageTitle(agenda ? `${stageName}: ${agenda.title}` : '');
  // Leaving for the list (button or browser Back) returns focus to this agenda's row.
  useEffect(() => () => {
    // The app routes by path (/app/agendas); the URL has already changed when this runs.
    if (/^\/app\/agendas(\/(agendas|queue|create))?\/?$/.test(window.location.pathname)) agendaReturn.id = agendaId;
  }, [agendaId]);
  const [importOpen, setImportOpen] = useState(false);
  const [moreOpen, setMoreOpen] = useState(false);
  const moreMenuRef = useRef(null);

  useEffect(() => {
    if (!moreOpen) return undefined;
    const onDocClick = (e) => {
      if (moreMenuRef.current && !moreMenuRef.current.contains(e.target)) {
        setMoreOpen(false);
      }
    };
    const onKey = (e) => {
      if (e.key === 'Escape') {
        if (moreMenuRef.current?.contains(document.activeElement)) moreBtnRef.current?.focus();
        setMoreOpen(false);
      }
    };
    document.addEventListener('mousedown', onDocClick);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onDocClick);
      document.removeEventListener('keydown', onKey);
    };
  }, [moreOpen]);
  const showToast = useToast();
  const { askConfirm, confirmDialog } = useConfirmDialog();

  // Menu actions remove the focused item: hand focus back to the menu button first.
  const closeMore = () => {
    moreBtnRef.current?.focus();
    setMoreOpen(false);
  };

  const loadAll = useCallback(async () => {
    const [ag, prefs, allAgs, backlog, forAgendaBacklog] = await Promise.all([
      api(`/api/agendas/${agendaId}`),
      api('/api/agendas/preferences'),
      fetchAllPages('/api/agendas', { firstPageBare: true }),
      backlogOn ? fetchAllPages('/api/agendas/backlog', { firstPageBare: true }) : Promise.resolve([]),
      backlogOn ? fetchAllPages(`/api/agendas/backlog/for-agenda/${agendaId}`, { firstPageBare: true }) : Promise.resolve([]),
    ]);
    setDefaultMeetingTime(prefs.meeting_time || '');
    setPostingNoticeHours(Number(prefs.posting_notice_hours ?? 72));
    setConfiguredBodies(Array.isArray(prefs.bodies) ? prefs.bodies : []);
    setConfiguredSections(Array.isArray(prefs.sections) ? prefs.sections : []);
    setConfiguredCategories(
      Array.isArray(prefs.categories) && prefs.categories.length
        ? prefs.categories.map(c => ({ name: c.name, warn_on_leave: !!c.warn_on_leave }))
        : [
            { name: 'In-Progress Agendas', warn_on_leave: false },
            { name: 'Finalized Agendas', warn_on_leave: true },
          ],
    );
    setAgendasList(Array.isArray(allAgs) ? allAgs : []);
    onBacklogCount?.(Array.isArray(backlog) ? backlog : []);
    setBacklogMatches(Array.isArray(forAgendaBacklog) ? forAgendaBacklog : []);
    setPopupDismissed(false);
    setAgenda(ag);
    setLoadErr('');
  }, [agendaId, backlogOn, onBacklogCount]);

  const loadFirst = useCallback(() => loadAll().catch((err) => setLoadErr(err.message || 'The agenda could not be loaded.')), [loadAll]);

  useEffect(() => {
    loadFirst();
  }, [loadFirst]);

  useEffect(() => {
    const onAiAction = () => loadAll().catch(() => {}); // a background refresh: what is on screen stays
    window.addEventListener('dockethall:ai-action', onAiAction);
    return () => window.removeEventListener('dockethall:ai-action', onAiAction);
  }, [loadAll]);

  if (!agenda) {
    return (
      <section id="section-agendas">
        {loadErr ? (
          <>
            <button type="button" className="btn sm" style={{ marginBottom: '.75rem' }} onClick={() => onNavigate('#agendas')}><span aria-hidden="true">←</span> Back to Agendas</button>
            <LoadError message={loadErr} onRetry={() => { setLoadErr(''); loadFirst(); }} />
          </>
        ) : <div className="muted" role="status">Loading agenda…</div>}
      </section>
    );
  }

  /** Run one action at a time, so a double click never creates things twice. */
  const runOnce = async (action) => {
    if (busy) return;
    setBusy(true);
    try {
      await action();
    } catch (err) {
      showToast(err.message || 'Request failed', 'error');
    } finally {
      setBusy(false);
    }
  };

  const assignBacklogItem = (it, copy) => runOnce(async () => {
    const restore = holdFocus();
    await api(`/api/agendas/backlog/${it.id}/assign`, {
      method: 'POST', body: JSON.stringify({ target_agenda_id: agenda.id, copy }),
    });
    showToast(`${copy ? 'Copied' : 'Added'} "${it.title}" to agenda`, 'ok');
    await loadAll();
    restore();
  });

  const handleStandalonePdfUpload = async (kind, file) => {
    if (!file) return;
    const isMinutes = kind === 'minutes';
    const endpoint = isMinutes ? `/api/agendas/${agenda.id}/minutes-pdf` : `/api/agendas/${agenda.id}/packet-pdf`;
    const label = isMinutes ? 'minutes' : 'agenda';
    const fd = new FormData();
    fd.append('file', file);
    try {
      await api(endpoint, { method: 'POST', body: fd });
      setSaveMsg({ text: `Uploaded standalone ${label} PDF (${file.name}).`, isError: false });
      announce(`Uploaded standalone ${label} PDF`);
      await loadAll();
      await warnPdf(file, showToast);
    } catch (err) {
      setSaveMsg({ text: err.message || 'Upload failed', isError: true, error: err });
    }
  };

  const activeTab = (tab === 'contents' || tab === 'live' || tab === 'minutes') ? tab : 'edit';
  const isMeetingStage = activeTab === 'live' || activeTab === 'minutes';
  const setTab = (nextTab) => {
    const suffix = nextTab === 'edit' ? '' : `/${nextTab}`;
    onNavigate(`#agendas/${agenda.id}${suffix}`);
  };

  const unreadableTime = agenda.meeting_time && !toTimeInputValue(agenda.meeting_time) ? agenda.meeting_time : '';
  const bodyOpts = [...configuredBodies];
  if (agenda.body && !bodyOpts.includes(agenda.body)) bodyOpts.unshift(agenda.body);

  const catNames = configuredCategories.map(c => c.name);
  if (agenda.status && !catNames.includes(agenda.status)) catNames.unshift(agenda.status);

  const showFinalized = Boolean(agenda.finalized_at && categoryBadgeClass(agenda.status, configuredCategories) === 'badge active');
  const logs = Array.isArray(agenda.activity_log) ? agenda.activity_log : [];

  return (
    <section id="section-agendas">
      <div className="between" style={{ marginBottom: '.75rem' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '.75rem', flexWrap: 'wrap' }}>
          <button type="button" className="btn sm" onClick={() => onNavigate('#agendas')}><span aria-hidden="true">←</span> Back to Agendas</button>
          <h1 ref={headingRef} tabIndex={-1} style={{ margin: 0 }}>
            <InlineEditable
              value={agenda.title}
              required
              title="Click to edit meeting name"
              onSave={async (next) => setAgenda(await api(`/api/agendas/${agenda.id}`, {
                method: 'PATCH', body: JSON.stringify({ title: next }),
              }))}
            />
          </h1>
          {agenda.status && (
            <span className={categoryBadgeClass(agenda.status, configuredCategories)}>{agenda.status}</span>
          )}
          {agenda.amended_at && (
            <span className="badge draft" title={`Amended ${formatDate(agenda.amended_at)}`}>Amended</span>
          )}
        </div>
        <div className="actions">
          <span id="agenda-category-hint" className="muted" style={{ fontSize: '.8rem' }}>Category saves when changed</span>
          <select
            className="btn"
            style={{ width: 'auto', maxWidth: '100%' }}
            aria-describedby="agenda-category-hint"
            aria-label="Agenda Category"
            title="Saves when changed"
            value={agenda.status || ''}
            onChange={async (e) => {
              const nextStatus = e.target.value;
              if (!(await confirmCategoryChange({
                agenda, nextStatus, categories: configuredCategories, noticeHours: postingNoticeHours, defaultMeetingTime,
              }))) return;
              await runOnce(async () => setAgenda(await api(`/api/agendas/${agenda.id}`, {
                method: 'PATCH', body: JSON.stringify({ status: nextStatus }),
              })));
            }}
          >
            <option value="">(No Category)</option>
            {catNames.map(cn => <option key={cn} value={cn}>{cn}</option>)}
          </select>
          {activeTab === 'minutes' ? (
            <a className="btn primary" href={`/api/agendas/${agenda.id}/minutes.pdf`} target="_blank" rel="noreferrer">View Minutes PDF<span className="sr-only"> (opens in new tab)</span></a>
          ) : (
            <a className="btn primary" href={`/api/agendas/${agenda.id}/packet.pdf`} target="_blank" rel="noreferrer">View Packet PDF<span className="sr-only"> (opens in new tab)</span></a>
          )}
          <div
            ref={moreMenuRef}
            style={{ position: 'relative' }}
            onBlur={(e) => { if (e.relatedTarget && !e.currentTarget.contains(e.relatedTarget)) setMoreOpen(false); }}
          >
            <button
              ref={moreBtnRef}
              type="button"
              className="btn"
              aria-expanded={moreOpen}
              aria-controls="agenda-more-actions-menu"
              onClick={() => setMoreOpen(v => !v)}
            >
              More Actions <span aria-hidden="true">▾</span>
            </button>
            {moreOpen && (
              <div
                id="agenda-more-actions-menu"
                role="region"
                aria-label="More agenda actions"
                style={{
                  position: 'absolute',
                  right: 0,
                  top: 'calc(100% + 4px)',
                  minWidth: '230px',
                  background: 'var(--cd-white)',
                  border: '1px solid var(--cd-slate-300)',
                  borderRadius: '8px',
                  boxShadow: '0 10px 25px var(--cd-shade)',
                  padding: '.35rem',
                  zIndex: 40,
                  display: 'grid',
                  gap: '.2rem',
                }}
              >
                <div style={{ fontSize: '.7rem', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '.05em', color: 'var(--cd-slate-600)', padding: '.25rem .45rem .1rem' }}>
                  PDFs &amp; Accessibility
                </div>
                <a className="btn sm" style={{ justifyContent: 'flex-start', textAlign: 'left' }} href={`/api/agendas/${agenda.id}/packet.pdf?summary=1`} target="_blank" rel="noreferrer" onClick={closeMore}>View Summary PDF<span className="sr-only"> (opens in new tab)</span></a>
                <a className="btn sm" style={{ justifyContent: 'flex-start', textAlign: 'left' }} href={`/api/agendas/${agenda.id}/packet.pdf?download=1`} target="_blank" rel="noreferrer" onClick={closeMore}>Download Packet PDF<span className="sr-only"> (opens in new tab)</span></a>
                {activeTab !== 'minutes' && (
                  <a className="btn sm" style={{ justifyContent: 'flex-start', textAlign: 'left' }} href={`/api/agendas/${agenda.id}/minutes.pdf`} target="_blank" rel="noreferrer" onClick={closeMore}>View Minutes PDF<span className="sr-only"> (opens in new tab)</span></a>
                )}
                <a className="btn sm" style={{ justifyContent: 'flex-start', textAlign: 'left' }} href={`/api/agendas/${agenda.id}/minutes.pdf?download=1`} target="_blank" rel="noreferrer" onClick={closeMore}>Download Minutes PDF<span className="sr-only"> (opens in new tab)</span></a>
                <PdfComplianceButton url={`/api/agendas/${agenda.id}/packet.pdf/compliance`} title="Packet PDF" label="Check Packet Accessibility" className="btn sm" style={{ justifyContent: 'flex-start', textAlign: 'left' }} />
                <PdfComplianceButton url={`/api/agendas/${agenda.id}/packet.pdf/compliance?summary=1`} title="Summary PDF" label="Check Summary Accessibility" className="btn sm" style={{ justifyContent: 'flex-start', textAlign: 'left' }} />
                <PdfComplianceButton url={`/api/agendas/${agenda.id}/minutes.pdf/compliance`} title="Minutes PDF" label="Check Minutes Accessibility" className="btn sm" style={{ justifyContent: 'flex-start', textAlign: 'left' }} />
                <label className="btn sm" style={{ cursor: 'pointer', margin: 0, justifyContent: 'flex-start', textAlign: 'left' }}>
                  {agenda.has_uploaded_packet ? 'Replace Uploaded Agenda PDF' : 'Upload Existing Agenda PDF'}
                  <input
                    type="file"
                    accept=".pdf,application/pdf"
                    className="sr-only"
                    onChange={async (e) => {
                      const file = e.target.files?.[0];
                      e.target.value = '';
                      closeMore();
                      await handleStandalonePdfUpload('packet', file);
                    }}
                  />
                </label>
                {agenda.has_uploaded_packet && (
                  <button
                    type="button"
                    className="btn sm danger"
                    style={{ justifyContent: 'flex-start', textAlign: 'left' }}
                    onClick={async () => {
                      closeMore();
                      if (!(await confirmAction('Remove the uploaded agenda PDF and revert to assembled packet generation?'))) return;
                      await api(`/api/agendas/${agenda.id}/packet-pdf`, { method: 'DELETE' });
                      setSaveMsg({ text: 'Reverted to assembled agenda packet.', isError: false });
                      await loadAll();
                    }}
                  >
                    Revert to Assembled Agenda ({agenda.uploaded_packet_name || 'PDF'})
                  </button>
                )}
                <label className="btn sm" style={{ cursor: 'pointer', margin: 0, justifyContent: 'flex-start', textAlign: 'left' }}>
                  {agenda.has_uploaded_minutes ? 'Replace Uploaded Minutes PDF' : 'Upload Existing Minutes PDF'}
                  <input
                    type="file"
                    accept=".pdf,application/pdf"
                    className="sr-only"
                    onChange={async (e) => {
                      const file = e.target.files?.[0];
                      e.target.value = '';
                      closeMore();
                      await handleStandalonePdfUpload('minutes', file);
                    }}
                  />
                </label>
                {agenda.has_uploaded_minutes && (
                  <button
                    type="button"
                    className="btn sm danger"
                    style={{ justifyContent: 'flex-start', textAlign: 'left' }}
                    onClick={async () => {
                      closeMore();
                      if (!(await confirmAction('Remove the uploaded minutes PDF and revert to generated minutes?'))) return;
                      await api(`/api/agendas/${agenda.id}/minutes-pdf`, { method: 'DELETE' });
                      setSaveMsg({ text: 'Reverted to generated minutes PDF.', isError: false });
                      await loadAll();
                    }}
                  >
                    Revert to Generated Minutes ({agenda.uploaded_minutes_name || 'PDF'})
                  </button>
                )}
                <div style={{ borderTop: '1px solid var(--cd-slate-200)', margin: '.2rem 0' }} />
                <div style={{ fontSize: '.7rem', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '.05em', color: 'var(--cd-slate-600)', padding: '.15rem .45rem .1rem' }}>
                  Reuse &amp; Templates
                </div>
                <button
                  type="button"
                  className="btn sm"
                  style={{ justifyContent: 'flex-start', textAlign: 'left' }}
                  onClick={() => runOnce(async () => {
                    closeMore();
                    const cloned = await api(`/api/agendas/${agenda.id}/clone`, { method: 'POST' });
                    onNavigate(`#agendas/${cloned.id}`);
                  })}
                >
                  Clone Agenda
                </button>
                <button
                  type="button"
                  className="btn sm"
                  style={{ justifyContent: 'flex-start', textAlign: 'left' }}
                  onClick={async () => {
                    closeMore();
                    const name = await askConfirm({
                      title: 'Save as Template',
                      promptLabel: 'Template name',
                      promptDefault: `${agenda.body || 'Meeting'} Template`,
                      confirmLabel: 'Save Template',
                    });
                    if (!name || !name.trim()) return;
                    await api(`/api/agendas/${agenda.id}/save-template`, {
                      method: 'POST', body: JSON.stringify({ name: name.trim() }),
                    });
                    setSaveMsg({ text: 'Template saved.', isError: false });
                  }}
                >
                  Save as Template
                </button>
              </div>
            )}
          </div>
        </div>
      </div>

      {(showFinalized || agenda.amended_at || logs.length > 0) && (() => {
        let noticeAudit = null;
        if (showFinalized && agenda.finalized_at && agenda.meeting_date) {
          const finMs = new Date(agenda.finalized_at).getTime();
          const timePart = toTimeInputValue(agenda.meeting_time || defaultMeetingTime) || '00:00';
          const mtgMs = new Date(`${agenda.meeting_date}T${timePart}:00`).getTime();
          if (!Number.isNaN(finMs) && !Number.isNaN(mtgMs)) {
            const hrs = Math.floor((mtgMs - finMs) / (1000 * 60 * 60)); // whole hours: 71.5 is not 72
            const meets = postingNoticeHours <= 0 || hrs >= postingNoticeHours;
            noticeAudit = { hrs, meets };
          }
        }
        return (
          <div className="muted" style={{ fontSize: '.85rem', marginBottom: '.65rem', display: 'flex', flexWrap: 'wrap', gap: '.45rem', alignItems: 'center' }}>
            {showFinalized && <span>Posted / Finalized: {formatDate(agenda.finalized_at)}</span>}
            {noticeAudit && (
              <span className={`badge ${noticeAudit.meets ? 'active' : 'draft'}`}>
                {noticeAudit.hrs >= 0
                  ? `Posted ${noticeAudit.hrs}h before meeting (${noticeAudit.meets ? `Meets ${postingNoticeHours}h notice` : `Under ${postingNoticeHours}h notice`})`
                  : 'Posted after meeting start'}
              </span>
            )}
            {agenda.amended_at && <span>· Amended: {formatDate(agenda.amended_at)}</span>}
            {logs.length > 0 && (
              <details style={{ display: 'inline-block', marginLeft: showFinalized ? '.4rem' : 0 }}>
                <summary style={{ cursor: 'pointer', color: 'var(--cd-blue-700)' }}>Status Log ({logs.length})</summary>
                <ul style={{ margin: '.35rem 0 0', paddingLeft: '1.1rem' }}>
                  {logs.map((ev, i) => (
                    <li key={i}>
                      {ev.created_at ? formatDate(ev.created_at) : ''} — {ev.action}
                      {ev.actor ? ` by ${ev.actor}` : ''}
                      {ev.note ? ` (${ev.note})` : ''}
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </div>
        );
      })()}

      <form
        className="row"
        style={{ marginBottom: '1rem', alignItems: 'flex-end' }}
        onSubmit={async (e) => {
          e.preventDefault();
          if (busy) return;
          if (!Object.keys(changed).length) {
            setSaveMsg({ text: 'No changes to save.', isError: false });
            return;
          }
          const payload = { ...changed };
          if ('media_url' in changed || 'media_type' in changed) {
            payload.media_url = details.media_url.trim();
            payload.media_type = payload.media_url ? (details.media_type || 'video') : '';
            // A confirmation covers one recording, so always say what it is for this one.
            payload.media_captions_confirmed = details.media_captions_confirmed;
          }
          setSaveMsg({ text: '', isError: false });
          setBusy(true);
          try {
            setAgenda(await api(`/api/agendas/${agenda.id}`, { method: 'PATCH', body: JSON.stringify(payload) }));
            markSaved(changed);
            setSaveMsg({ text: 'Saved.', isError: false });
            announce('Meeting details saved');
          } catch (err) {
            setSaveMsg({ text: err.message, isError: true, error: err });
          } finally {
            setBusy(false);
          }
        }}
      >
        <div className="field">
          <label htmlFor="detail-body-select">Governing Body (required)</label>
          <select id="detail-body-select" required value={details.body} onChange={(e) => setDetails({ body: e.target.value })}>
            {bodyOpts.map(b => <option key={b} value={b}>{b}</option>)}
          </select>
        </div>
        <div className="field">
          <label htmlFor="detail-date-input">Meeting Date (required)</label>
          <input id="detail-date-input" type="date" required value={details.meeting_date} onChange={(e) => setDetails({ meeting_date: e.target.value })} />
        </div>
        <div className="field">
          <label htmlFor="detail-time-input">Meeting Time</label>
          <input id="detail-time-input" type="time" aria-describedby={unreadableTime ? 'detail-time-hint' : undefined} value={details.meeting_time} onChange={(e) => setDetails({ meeting_time: e.target.value })} />
          {unreadableTime && <span id="detail-time-hint" className="muted" style={{ fontSize: '.8rem' }}>Currently &ldquo;{unreadableTime}&rdquo;; kept unless you pick a time.</span>}
        </div>
        <div className="field" style={{ minWidth: 120 }}>
          <label htmlFor="detail-media-type">Media Type</label>
          <select id="detail-media-type" value={details.media_type} onChange={(e) => setDetails({ media_type: e.target.value })}>
            <option value="">None</option>
            <option value="video">Video</option>
            <option value="audio">Audio</option>
          </select>
        </div>
        <div className="field" style={{ flex: 2, minWidth: 'min(315px, 100%)' }}>
          <label htmlFor="detail-media-url">Meeting Media URL (optional)</label>
          <input
            id="detail-media-url"
            className="input"
            type="url"
            aria-describedby="detail-media-captions-hint"
            placeholder="https://youtube.com/... or recording URL"
            value={details.media_url}
            onChange={(e) => setDetails({ media_url: e.target.value, media_captions_confirmed: false })}
          />
          <span id="detail-media-captions-hint" className="muted" style={{ fontSize: '.8rem' }}>A published video needs captions you have reviewed; audio needs a transcript. Unchecked automatic captions are not enough.</span>
        </div>
        {details.media_url.trim() !== '' && (
          <fieldset style={{ flexBasis: '100%', border: '1px solid var(--cd-slate-300)', borderRadius: 6, padding: '.6rem' }}>
            <legend style={{ fontWeight: 600, fontSize: '.9rem' }}>Captions and transcript</legend>
            <div className="field">
              <label htmlFor="detail-media-transcript">Transcript {details.media_type === 'audio' ? '(required to publish)' : '(optional)'}</label>
              <textarea
                id="detail-media-transcript"
                data-field="media_transcript"
                rows={5}
                maxLength={500000}
                value={details.media_transcript}
                onChange={(e) => setDetails({ media_transcript: e.target.value })}
              />
            </div>
            {details.media_type !== 'audio' && (
              <div className="field">
                <label htmlFor="detail-media-captions-file">Caption file (WebVTT, .vtt)</label>
                <input
                  id="detail-media-captions-file"
                  type="file"
                  accept=".vtt,text/vtt"
                  aria-describedby="detail-captions-file-hint"
                  onChange={(e) => {
                    const input = e.target;
                    const file = input.files?.[0];
                    if (!file) return;
                    const fd = new FormData();
                    fd.append('file', file);
                    changeCaptions({ method: 'POST', body: fd }, 'Caption file uploaded').finally(() => { input.value = ''; });
                  }}
                />
                <span id="detail-captions-file-hint" className="muted" style={{ fontSize: '.8rem' }}>
                  Save the media URL first. Captions from YouTube or Vimeo are reviewed on that site; upload a file for a direct video link.
                </span>
                {agenda.media_captions_name && (
                  <div style={{ marginTop: '.3rem' }}>
                    Current file: {agenda.media_captions_name}{' '}
                    <button type="button" className="btn sm" onClick={async () => {
                      if (!(await confirmAction({ message: `Remove the caption file "${agenda.media_captions_name}"? Viewers will no longer have these captions.`, confirmLabel: 'Remove Caption File', danger: true }))) return;
                      await changeCaptions({ method: 'DELETE' }, 'Caption file removed');
                    }}>Remove caption file</button>
                  </div>
                )}
              </div>
            )}
            <label className="checkbox-row">
              <input
                type="checkbox"
                data-field="media_captions_confirmed"
                style={{ width: 'auto' }}
                checked={details.media_captions_confirmed}
                onChange={(e) => setDetails({ media_captions_confirmed: e.target.checked })}
              />
              <span>I have checked that the {details.media_type === 'audio' ? 'transcript' : 'captions'} for this recording are complete and accurate</span>
            </label>
          </fieldset>
        )}
        <BusyButton type="submit" className="btn sm primary" busy={busy}>Save Details</BusyButton>
        {saveMsg.text && !saveMsg.isError && <span role="status" className="ok-msg" style={{ margin: 0 }}>{saveMsg.text}</span>}
        <FormError error={saveMsg.isError ? (saveMsg.error || saveMsg.text) : null} fields={{ body: 'detail-body-select', meeting_date: 'detail-date-input', meeting_time: 'detail-time-input', media_type: 'detail-media-type', media_url: 'detail-media-url' }} />
      </form>

      {backlogMatches.length > 0 && !popupDismissed && !isAgendaFinalized(agenda, configuredCategories) && (
        <div className="card" style={{ background: 'var(--cd-amber-50)', borderColor: 'var(--cd-amber-300)', marginBottom: '1rem' }}>
          <div className="between" style={{ marginBottom: '.5rem' }}>
            <strong style={{ color: 'var(--cd-amber-800)' }}>
              {backlogMatches.length} scheduled / backlog item(s) ready for this agenda
            </strong>
            <button type="button" className="btn sm" aria-label="Dismiss backlog suggestions" onClick={(e) => { const restore = holdFocus(e.currentTarget); setPopupDismissed(true); restore(); }}>Dismiss</button>
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '.45rem' }}>
            {backlogMatches.map(it => {
              const isRec = it.recurrence && it.recurrence !== 'none';
              const docCnt = (it.documents || []).length;
              const parts = [];
              if (isRec) parts.push(recurrenceLabel(it));
              if (it.target_date) parts.push(`Due: ${formatDateOnly(it.target_date)}`);
              if (it.assigned_to) parts.push(`Assigned: ${it.assigned_to}`);
              if (it.section) parts.push(it.section);
              if (docCnt) parts.push(`${docCnt} doc(s)`);
              return (
                <div key={it.id} className="between" style={{ background: 'var(--cd-white)', border: '1px solid var(--cd-amber-200)', borderRadius: '6px', padding: '.45rem .65rem', gap: '.6rem' }}>
                  <div>
                    <strong>{it.title}</strong>
                    {parts.length > 0 && <span className="muted"> — {parts.join(' · ')}</span>}
                  </div>
                  <div className="actions">
                    <BusyButton
                      type="button"
                      className="btn sm primary"
                      busy={busy}
                      aria-label={`Add to Agenda: ${it.title}`}
                      data-focus-group="backlog-add"
                      onClick={() => assignBacklogItem(it, isRec)}
                    >
                      Add to Agenda
                    </BusyButton>
                    {!isRec && (
                      <BusyButton
                        type="button"
                        className="btn sm"
                        busy={busy}
                        aria-label={`Copy: ${it.title}`}
                        data-focus-group="backlog-copy"
                        onClick={() => assignBacklogItem(it, true)}
                      >
                        Copy
                      </BusyButton>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      <div className="tabs" role="tablist" aria-label="Agenda workflow stages" onKeyDown={handleTabListKeyDown}>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'edit'}
          tabIndex={activeTab === 'edit' ? 0 : -1}
          className={`btn sm${activeTab === 'edit' ? ' active' : ''}`}
          onClick={() => setTab('edit')}
        >
          1. Build &amp; Items
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'contents'}
          tabIndex={activeTab === 'contents' ? 0 : -1}
          className={`btn sm${activeTab === 'contents' ? ' active' : ''}`}
          onClick={() => setTab('contents')}
        >
          2. Packet &amp; Publish
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={isMeetingStage}
          tabIndex={isMeetingStage ? 0 : -1}
          className={`btn sm${isMeetingStage ? ' active' : ''}`}
          onClick={() => setTab(activeTab === 'minutes' ? 'minutes' : 'live')}
        >
          3. Meeting &amp; Minutes
        </button>
      </div>

      {activeTab === 'edit' && (
        <AgendaItemsTab
          agenda={agenda}
          agendasList={agendasList}
          configuredBodies={configuredBodies}
          configuredSections={configuredSections}
          onAgendaUpdated={setAgenda}
          onNavigate={onNavigate}
          onOpenImportDialog={() => setImportOpen(true)}
          onRefreshAgenda={loadAll}
        />
      )}
      {activeTab === 'contents' && (
        <>
          <div className="card" style={{ marginBottom: '1rem' }}>
            <div className="between" style={{ gap: '.75rem', flexWrap: 'wrap' }}>
              <div>
                <h2 style={{ margin: '0 0 .2rem' }}>Packet &amp; Publishing</h2>
                <p className="muted" style={{ margin: 0, fontSize: '.88rem' }}>
                  Review the packet order, verify PDF accessibility, and switch the agenda category to <strong>Finalized</strong> when ready to publish.
                </p>
              </div>
              <div className="actions" style={{ flexWrap: 'wrap' }}>
                <a className="btn sm" href={`/api/agendas/${agenda.id}/packet.pdf?summary=1`} target="_blank" rel="noreferrer">Summary PDF<span className="sr-only"> (opens in new tab)</span></a>
                <a className="btn sm primary" href={`/api/agendas/${agenda.id}/packet.pdf`} target="_blank" rel="noreferrer">Full Packet PDF<span className="sr-only"> (opens in new tab)</span></a>
                <a className="btn sm" href={`/api/agendas/${agenda.id}/packet.pdf?download=1`} target="_blank" rel="noreferrer">Download Packet<span className="sr-only"> (opens in new tab)</span></a>
                <PdfComplianceButton url={`/api/agendas/${agenda.id}/packet.pdf/compliance`} title="Packet PDF" label="Check Accessibility" className="btn sm" />
              </div>
            </div>
          </div>
          <AgendaContentsTab agenda={agenda} />
        </>
      )}
      {isMeetingStage && (
        <>
          <div className="card" style={{ padding: '.65rem 1rem', marginBottom: '1rem' }}>
            <div className="between" style={{ gap: '.75rem', flexWrap: 'wrap' }}>
              <div className="actions" role="group" aria-label="Meeting and minutes mode">
                <button
                  type="button"
                  aria-pressed={activeTab === 'live'}
                  className={`btn sm${activeTab === 'live' ? ' primary' : ''}`}
                  onClick={() => setTab('live')}
                >
                  Live Clerk Console
                </button>
                <button
                  type="button"
                  aria-pressed={activeTab === 'minutes'}
                  className={`btn sm${activeTab === 'minutes' ? ' primary' : ''}`}
                  onClick={() => setTab('minutes')}
                >
                  Full Minutes &amp; PDF
                </button>
              </div>
              <span className="muted" style={{ fontSize: '.84rem' }}>
                Motions, seconds, and roll-call votes captured in Live Console save directly to the meeting minutes.
              </span>
            </div>
          </div>
          {activeTab === 'live' ? (
            <LiveMeetingTab
              agenda={agenda}
              onAgendaUpdated={setAgenda}
              onSwitchTab={(t) => setTab(t)}
            />
          ) : (
            <AgendaMinutesTab agenda={agenda} onAgendaUpdated={setAgenda} onReload={loadAll} onNavigate={onNavigate} />
          )}
        </>
      )}

      <AgendaCommentsPanel agendaId={agenda.id} />

      <ImportAgendaDialog
        open={importOpen}
        currentAgendaId={agenda.id}
        onClose={() => setImportOpen(false)}
        onImported={loadAll}
      />
      {confirmDialog}
    </section>
  );
}

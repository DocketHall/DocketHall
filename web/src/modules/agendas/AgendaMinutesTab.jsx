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

import React, { useCallback, useEffect, useState } from 'react';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import DataTable from '../../core/DataTable.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import ModalDialog from '../../core/ModalDialog.jsx';
import { api, formatDateOnly } from '../../core/api.js';
import LoadError from '../../core/LoadError.jsx';
import { itemMinutes, rollCallRows, trimmed, voteChange } from './rollCall.js';
import { useRecordEdits } from '../../core/recordForm.js';
import { announce } from '../../core/announce.js';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import { warnPdf } from '../../core/warnPdf.js';
import { useToast } from '../../core/toast.jsx';
import { fetchAllPages } from '../../core/fetchAllPages.js';

function ItemMinutesCard({ agendaId, item, rosterMembers, onSaved }) {
  const { values, changed, setValues, markSaved } = useRecordEdits(item.id, itemMinutes(item));
  const [addedMembers, setAddedMembers] = useState([]);
  const [newMember, setNewMember] = useState('');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState({ text: '', isError: false });
  const rollCall = rollCallRows(values.minutes_roll_call, [...rosterMembers, ...addedMembers]);

  function addMemberToRollCall() {
    const m = newMember.trim();
    if (!m) return;
    if (!rollCall.some((r) => r.member.toLowerCase() === m.toLowerCase())) {
      setAddedMembers((prev) => [...prev, m]);
    }
    setNewMember('');
  }

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!Object.keys(changed).length) {
      setMsg({ text: 'No changes to save.', isError: false });
      return;
    }
    setBusy(true);
    setMsg({ text: '', isError: false });
    try {
      const updated = await api(`/api/agendas/${agendaId}/items/${item.id}`, {
        method: 'PATCH',
        body: JSON.stringify(trimmed(changed)),
      });
      onSaved?.(updated);
      markSaved(changed);
      setMsg({ text: 'Saved.', isError: false });
      announce(`Minutes saved for item ${item.position}`);
    } catch (err) {
      setMsg({ text: err.message, isError: true, error: err });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="card" role="group" aria-labelledby={`minutes-item-${item.id}`}>
      <div className="between" style={{ marginBottom: '.65rem', gap: '.5rem', flexWrap: 'wrap' }}>
        <h3 id={`minutes-item-${item.id}`} style={{ margin: 0, fontSize: '1rem' }}>{item.position}. {item.title}</h3>
        <div style={{ display: 'flex', alignItems: 'center', gap: '.4rem' }}>
          <label htmlFor={`agendaminutestab-ord-res-${item.id}`} className="muted" style={{ fontSize: '.8rem' }}>Ord / Res #:</label>
          <input id={`agendaminutestab-ord-res-${item.id}`}
            style={{ width: 150 }}
            placeholder="e.g. Ord. 2026-04"
            value={values.ordinance_number}
            onChange={(e) => setValues({ ordinance_number: e.target.value })}
          />
        </div>
      </div>
      <form onSubmit={handleSubmit}>
        <div className="row" style={{ marginBottom: '.6rem' }}>
          <div className="field" style={{ minWidth: '150px', flex: 1 }}>
            <label htmlFor={`agendaminutestab-action-taken-${item.id}`}>Action Taken</label>
            <input id={`agendaminutestab-action-taken-${item.id}`} list="minutes-action-datalist" placeholder="e.g. Passed / Approved" value={values.minutes_action} onChange={(e) => setValues({ minutes_action: e.target.value })} />
          </div>
          <div className="field" style={{ minWidth: '150px', flex: 1 }}>
            <label htmlFor={`agendaminutestab-motion-by-${item.id}`}>Motion By</label>
            <input id={`agendaminutestab-motion-by-${item.id}`} placeholder="e.g. Councilmember Lee" value={values.minutes_motion_by} onChange={(e) => setValues({ minutes_motion_by: e.target.value })} />
          </div>
          <div className="field" style={{ minWidth: '150px', flex: 1 }}>
            <label htmlFor={`agendaminutestab-seconded-by-${item.id}`}>Seconded By</label>
            <input id={`agendaminutestab-seconded-by-${item.id}`} placeholder="e.g. Councilmember Patel" value={values.minutes_second_by} onChange={(e) => setValues({ minutes_second_by: e.target.value })} />
          </div>
          <div className="field" style={{ minWidth: '150px', flex: 1 }}>
            <label htmlFor={`agendaminutestab-vote-tally-${item.id}`}>Vote Tally</label>
            <input id={`agendaminutestab-vote-tally-${item.id}`} placeholder="e.g. 5-0" value={values.minutes_vote} onChange={(e) => setValues({ minutes_vote: e.target.value })} />
          </div>
        </div>

        <div style={{ marginBottom: '.65rem', padding: '.6rem', border: '1px solid var(--cd-slate-200)', borderRadius: 6, background: 'var(--cd-slate-50)' }}>
          <div className="between" style={{ marginBottom: '.4rem', flexWrap: 'wrap', gap: '.4rem' }}>
            <strong style={{ fontSize: '.86rem' }}>Roll-Call Votes</strong>
            <div style={{ display: 'flex', gap: '.35rem' }}>
              <label className="labelled-field">
                <span>Add councilmember</span>
                <input aria-label={`Add councilmember for item ${item.position}`}
                  style={{ width: 180 }}
                  placeholder="Add councilmember…"
                  value={newMember}
                  onChange={(e) => setNewMember(e.target.value)}
                  onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); addMemberToRollCall(); } }}
                />
              </label>
              <button type="button" className="btn sm" aria-label={`+ Member: item ${item.position}`} onClick={addMemberToRollCall}>+ Member</button>
            </div>
          </div>
          {!rollCall.length ? (
            <div className="muted" style={{ fontSize: '.82rem' }}>Add councilmembers above to record Aye / Nay / Abstain / Absent votes.</div>
          ) : (
            <div style={{ display: 'grid', gap: '.35rem' }}>
              {rollCall.map((rc) => (
                <div key={rc.member} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '.5rem', flexWrap: 'wrap' }}>
                  <span style={{ fontSize: '.88rem', fontWeight: 500 }}>{rc.member}</span>
                  <div style={{ display: 'flex', gap: '.25rem' }}>
                    {[
                      ['aye', 'Aye', 'var(--cd-green-700)'],
                      ['nay', 'Nay', 'var(--cd-red-700)'],
                      ['abstain', 'Abstain', 'var(--cd-amber-700)'],
                      ['absent', 'Absent', 'var(--cd-slate-600)'],
                    ].map(([vk, lbl, clr]) => {
                      const active = rc.vote === vk;
                      return (
                        <button
                          key={vk}
                          type="button"
                          className="btn sm"
                          aria-pressed={active}
                          aria-label={`${lbl}: ${rc.member}, item ${item.position}`}
                          onClick={() => setValues(voteChange(values, rollCall, rc.member, vk, { fillOutcome: true }))}
                          style={{
                            background: active ? clr : 'var(--cd-white)',
                            color: active ? 'var(--cd-white)' : 'var(--cd-slate-700)',
                            borderColor: active ? clr : 'var(--cd-slate-500)',
                          }}
                        >
                          {lbl}
                        </button>
                      );
                    })}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="field" style={{ marginBottom: '.6rem' }}>
          <label htmlFor={`agendaminutestab-minutes-discussion-notes-${item.id}`}>Minutes / Discussion Notes</label>
          <textarea id={`agendaminutestab-minutes-discussion-notes-${item.id}`} rows={2} placeholder="Summary of discussion, public comment, or conditions..." value={values.minutes_notes} onChange={(e) => setValues({ minutes_notes: e.target.value })} />
        </div>
        <div className="actions">
          <BusyButton type="submit" className="btn sm primary" aria-label={`Save Item Minutes: item ${item.position}`} busy={busy}>Save Item Minutes</BusyButton>
          {msg.text && !msg.isError && <span role="status" className="ok-msg" style={{ margin: 0 }}>{msg.text}</span>}
        </div>
        <div>
          <FormError
            error={msg.isError ? (msg.error || msg.text) : null}
            fields={{ minutes_action: `agendaminutestab-action-taken-${item.id}`, minutes_motion_by: `agendaminutestab-motion-by-${item.id}`, minutes_second_by: `agendaminutestab-seconded-by-${item.id}`, minutes_vote: `agendaminutestab-vote-tally-${item.id}`, minutes_notes: `agendaminutestab-minutes-discussion-notes-${item.id}`, ordinance_number: `agendaminutestab-ord-res-${item.id}` }}
          />
        </div>
      </form>
    </div>
  );
}

export default function AgendaMinutesTab({ agenda, onAgendaUpdated, onReload, onNavigate }) {
  const { values, changed, setValues, markSaved } = useRecordEdits(agenda.id, {
    minutes_attendance: agenda.minutes_attendance || '',
    minutes_notes: agenda.minutes_notes || '',
    minutes_status: agenda.minutes_status || 'draft',
  });
  const [savingMeta, setSavingMeta] = useState(false);
  const [rosterMembers, setRosterMembers] = useState([]);
  const [rosterErr, setRosterErr] = useState('');
  const [ordinancesErr, setOrdinancesErr] = useState('');
  const [ordinances, setOrdinances] = useState([]);
  const [showOrdinances, setShowOrdinances] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [uploadingMinutes, setUploadingMinutes] = useState(false);
  const [sendModalOpen, setSendModalOpen] = useState(false);
  const [targetAgendas, setTargetAgendas] = useState([]);
  const [targetAgendaId, setTargetAgendaId] = useState('');
  const [sendSection, setSendSection] = useState('Consent Agenda');
  const [sendTitle, setSendTitle] = useState('');
  const [sendMotion, setSendMotion] = useState('');
  const [sendSectionsList, setSendSectionsList] = useState([]);
  const [sendingApproval, setSendingApproval] = useState(false);
  const [sentTargetInfo, setSentTargetInfo] = useState(null);
  const [msg, setMsg] = useState({ text: '', isError: false });
  const [sendErr, setSendErr] = useState(null);
  const showToast = useToast();

  const loadRoster = useCallback(() => {
    setRosterErr('');
    api('/api/agendas/council-members')
      .then((d) => setRosterMembers(d.members || []))
      .catch((err) => setRosterErr(err.message || 'The council roster could not be loaded.'));
  }, []);
  useEffect(() => { loadRoster(); }, [loadRoster]);

  async function saveMeta(fields) {
    const updated = await api(`/api/agendas/${agenda.id}`, {
      method: 'PATCH',
      body: JSON.stringify(trimmed(fields)),
    });
    onAgendaUpdated?.(updated);
    markSaved(fields);
  }

  async function openSendForApprovalModal() {
    setSendModalOpen(true);
    setSendErr(null);
    const datePart = agenda.meeting_date ? ` (${formatDateOnly(agenda.meeting_date)})` : '';
    setSendTitle(`Approve Minutes — ${agenda.title}${datePart}`);
    setSendMotion(`Approve the minutes of ${agenda.title}${datePart} as presented.`);
    setMsg({ text: '', isError: false });
    try {
      const [ags, prefs] = await Promise.all([
        fetchAllPages('/api/agendas', { firstPageBare: true }),
        api('/api/agendas/preferences').catch(() => ({})),
      ]);
      const others = (Array.isArray(ags) ? ags : []).filter((a) => a.id !== agenda.id);
      setTargetAgendas(others);
      if (others.length > 0) {
        const unfinalized = others.find((a) => !a.finalized_at) || others[0];
        setTargetAgendaId(String(unfinalized.id));
      } else {
        setTargetAgendaId('');
      }
      const secs = Array.isArray(prefs?.sections) ? prefs.sections : [];
      setSendSectionsList(secs);
      if (secs.length > 0 && !secs.includes(sendSection)) {
        const consent = secs.find((s) => /consent|minutes/i.test(s));
        setSendSection(consent || secs[0]);
      }
    } catch (err) {
      setSendErr(err.message || 'Could not load target agendas');
    }
  }

  async function handleSendForApproval(e) {
    e.preventDefault();
    if (!targetAgendaId) return;
    setSendingApproval(true);
    setSendErr(null);
    setMsg({ text: '', isError: false });
    try {
      const res = await api(`/api/agendas/${agenda.id}/minutes/send-for-approval`, {
        method: 'POST',
        body: JSON.stringify({
          target_agenda_id: Number(targetAgendaId),
          section: sendSection.trim() || 'Consent Agenda',
          title: sendTitle.trim(),
          recommended_motion: sendMotion.trim(),
        }),
      });
      setSendModalOpen(false);
      setSentTargetInfo(res);
      setMsg({ text: `Added "${res.item_title}" to "${res.target_agenda_title}".`, isError: false });
      announce(`Added ${res.item_title} to ${res.target_agenda_title}`);
    } catch (err) {
      setSendErr(err.message ? err : 'Failed to send minutes to agenda');
    } finally {
      setSendingApproval(false);
    }
  }

  async function handleGenerateDraft() {
    setGenerating(true);
    setMsg({ text: '', isError: false });
    try {
      // The draft is added to the saved notes, so save what was typed first.
      const { minutes_status: _status, ...typed } = changed;
      if (Object.keys(typed).length) await saveMeta(typed);
      onAgendaUpdated?.(await api(`/api/agendas/${agenda.id}/generate-minutes-draft`, { method: 'POST' }));
      setMsg({ text: 'Auto-generated draft minutes from motions and roll-call votes.', isError: false });
      announce('Draft minutes generated');
    } catch (err) {
      setMsg({ text: err.message, isError: true });
    } finally {
      setGenerating(false);
    }
  }

  async function loadOrdinances() {
    setOrdinancesErr('');
    try {
      const d = await api('/api/agendas/ordinance-history');
      setOrdinances(d.items || []);
    } catch (err) {
      setOrdinancesErr(err.message || 'The passage history could not be loaded.');
    }
  }

  function toggleOrdinances() {
    if (!showOrdinances) loadOrdinances();
    setShowOrdinances(!showOrdinances);
  }

  async function handleUploadMinutesPdf(file) {
    if (!file) return;
    setUploadingMinutes(true);
    setMsg({ text: '', isError: false });
    const fd = new FormData();
    fd.append('file', file);
    try {
      const data = await api(`/api/agendas/${agenda.id}/minutes-pdf`, { method: 'POST', body: fd });
      if (onReload) {
        await onReload();
      } else {
        onAgendaUpdated?.({ ...agenda, ...data });
      }
      setMsg({ text: `Uploaded pre-made minutes PDF (${file.name}).`, isError: false });
      announce('Minutes PDF uploaded');
      await warnPdf(file, showToast);
    } catch (err) {
      setMsg({ text: err.message || 'Upload failed', isError: true });
    } finally {
      setUploadingMinutes(false);
    }
  }

  async function handleRevertMinutesPdf() {
    if (!(await confirmAction('Remove the uploaded minutes PDF and revert to generated minutes?'))) return;
    setUploadingMinutes(true);
    setMsg({ text: '', isError: false });
    try {
      const data = await api(`/api/agendas/${agenda.id}/minutes-pdf`, { method: 'DELETE' });
      if (onReload) {
        await onReload();
      } else {
        onAgendaUpdated?.({ ...agenda, ...data });
      }
      setMsg({ text: 'Reverted to generated minutes PDF.', isError: false });
    } catch (err) {
      setMsg({ text: err.message || 'Revert failed', isError: true });
    } finally {
      setUploadingMinutes(false);
    }
  }

  const handleMetaSave = async (e) => {
    e.preventDefault();
    if (!Object.keys(changed).length) {
      setMsg({ text: 'No changes to save.', isError: false });
      return;
    }
    setMsg({ text: '', isError: false });
    setSavingMeta(true);
    try {
      await saveMeta(changed);
      setMsg({ text: 'Saved.', isError: false });
      announce('Attendance and notes saved');
    } catch (err) {
      setMsg({ text: err.message, isError: true, error: err });
    } finally {
      setSavingMeta(false);
    }
  };

  const items = agenda.items || [];
  let lastSec = null;

  return (
    <div id="agenda-minutes-pane">
      <datalist id="minutes-action-datalist">
        <option value="Approved" />
        <option value="Approved as Amended" />
        <option value="Denied" />
        <option value="Tabled" />
        <option value="Referred" />
        <option value="No Action" />
        <option value="Informational" />
      </datalist>

      <div className="card">
        <div className="between" style={{ marginBottom: '.6rem' }}>
          <h2 style={{ margin: 0 }}>Meeting Attendance &amp; Summary</h2>
          <div style={{ display: 'flex', gap: '.4rem', alignItems: 'center', flexWrap: 'wrap' }}>
            {agenda.has_uploaded_minutes && (
              <span className="badge active" title={`Serving uploaded minutes PDF: ${agenda.uploaded_minutes_name || 'minutes.pdf'}`}>
                Pre-Made Minutes PDF
              </span>
            )}
            <span className={`badge ${agenda.minutes_status === 'approved' ? 'active' : 'draft'}`}>
              {agenda.minutes_status === 'approved' ? 'Approved Minutes' : 'Draft (PDF Watermarked)'}
            </span>
          </div>
        </div>
        <form onSubmit={handleMetaSave}>
          <div className="field" style={{ marginBottom: '.65rem', maxWidth: 360 }}>
            <label htmlFor="minutes-status">Minutes Approval Status</label>
            <select id="minutes-status" value={values.minutes_status} onChange={(e) => setValues({ minutes_status: e.target.value })}>
              <option value="draft">Draft (adds diagonal DRAFT watermark to PDF)</option>
              <option value="approved">Approved (final public minutes, no watermark)</option>
            </select>
          </div>
          <div className="field" style={{ marginBottom: '.65rem' }}>
            <label htmlFor="minutes-attendance">Attendance / Roll Call</label>
            <textarea id="minutes-attendance" rows={2} placeholder="Present: Mayor, Councilmembers... Absent: ..." value={values.minutes_attendance} onChange={(e) => setValues({ minutes_attendance: e.target.value })} />
          </div>
          <div className="field" style={{ marginBottom: '.65rem' }}>
            <label htmlFor="minutes-notes">General Meeting Notes / Call to Order &amp; Adjournment</label>
            <textarea id="minutes-notes" rows={2} placeholder="Called to order at 6:30 PM; adjourned at 8:15 PM." value={values.minutes_notes} onChange={(e) => setValues({ minutes_notes: e.target.value })} />
          </div>
          <div className="actions" style={{ flexWrap: 'wrap' }}>
            <BusyButton type="submit" className="btn sm primary" busy={savingMeta}>Save Attendance &amp; Notes</BusyButton>
            <BusyButton type="button" className="btn sm" onClick={handleGenerateDraft} busy={generating}>
              {generating ? 'Generating…' : 'Auto-Generate Draft Minutes'}
            </BusyButton>
            <button type="button" className="btn sm" onClick={openSendForApprovalModal}>
              Send to Agenda for Approval
            </button>
            <button type="button" className="btn sm" aria-expanded={showOrdinances} onClick={toggleOrdinances}>
              {showOrdinances ? 'Hide Ordinance History' : 'Ordinance Passage History'}
            </button>
            <label className="btn sm" style={{ cursor: uploadingMinutes ? 'wait' : 'pointer', margin: 0 }}>
              {uploadingMinutes ? 'Uploading…' : (agenda.has_uploaded_minutes ? 'Replace Pre-Made Minutes PDF' : 'Upload Pre-Made Minutes PDF')}
              <input
                type="file"
                accept=".pdf,application/pdf"
                className="sr-only"
                aria-disabled={uploadingMinutes || undefined}
                onClick={(e) => { if (uploadingMinutes) e.preventDefault(); }}
                onChange={async (e) => {
                  const file = e.target.files?.[0];
                  e.target.value = '';
                  await handleUploadMinutesPdf(file);
                }}
              />
            </label>
            {agenda.has_uploaded_minutes && (
              <BusyButton
                type="button"
                className="btn sm danger"
                busy={uploadingMinutes}
                onClick={handleRevertMinutesPdf}
              >
                Revert to Generated Minutes ({agenda.uploaded_minutes_name || 'PDF'})
              </BusyButton>
            )}
            {msg.text && !msg.isError && (
              <span role="status" className="ok-msg" style={{ margin: 0 }}>
                {msg.text}
                {sentTargetInfo?.target_agenda_id && (
                  <>
                    {' '}
                    <button
                      type="button"
                      className="link-btn"
                      style={{ fontSize: '.84rem', fontWeight: 600 }}
                      onClick={() => {
                        if (onNavigate) onNavigate(`#agendas/${sentTargetInfo.target_agenda_id}`);
                        else window.location.href = `/app#agendas/${sentTargetInfo.target_agenda_id}`;
                      }}
                    >
                      Open Target Agenda &rarr;
                    </button>
                  </>
                )}
              </span>
            )}
          </div>
          <FormError
            error={msg.isError ? (msg.error || msg.text) : null}
            fields={{ minutes_status: 'minutes-status', minutes_attendance: 'minutes-attendance', minutes_notes: 'minutes-notes' }}
          />
        </form>
      </div>

      {sendModalOpen && (
        <ModalDialog className="modal-backdrop" ariaLabel="Send Minutes to Agenda for Approval" onClose={() => setSendModalOpen(false)}>
          <div className="modal-card" style={{ maxWidth: 520, width: '94vw' }}>
            <div className="between" style={{ marginBottom: '.65rem' }}>
              <h2 style={{ margin: 0, fontSize: '1.1rem' }}>Send Minutes to Agenda for Approval</h2>
              <button type="button" className="btn sm" onClick={() => setSendModalOpen(false)}>Close</button>
            </div>
            <p className="muted" style={{ marginTop: 0, fontSize: '.86rem' }}>
              Creates an agenda item on the selected meeting and attaches the current minutes PDF for council/board approval.
            </p>
            <form onSubmit={handleSendForApproval}>
              <div className="field" style={{ marginBottom: '.65rem' }}>
                <label htmlFor="send-minutes-target">Target Agenda (required)</label>
                {targetAgendas.length === 0 ? (
                  <p className="muted" style={{ margin: '.25rem 0', fontSize: '.85rem' }}>
                    No other agendas found. Create a subsequent agenda first.
                  </p>
                ) : (
                  <select
                    id="send-minutes-target"
                    required
                    value={targetAgendaId}
                    onChange={(e) => setTargetAgendaId(e.target.value)}
                  >
                    {targetAgendas.map((a) => (
                      <option key={a.id} value={String(a.id)}>
                        {a.title}{a.meeting_date ? ` (${formatDateOnly(a.meeting_date)})` : ''}{a.status ? ` — ${a.status}` : ''}
                      </option>
                    ))}
                  </select>
                )}
              </div>
              <div className="field" style={{ marginBottom: '.65rem' }}>
                <label htmlFor="send-minutes-section">Agenda Section</label>
                <input
                  id="send-minutes-section"
                  list="send-minutes-sections-list"
                  value={sendSection}
                  onChange={(e) => setSendSection(e.target.value)}
                />
                {sendSectionsList.length > 0 && (
                  <datalist id="send-minutes-sections-list">
                    {sendSectionsList.map((s) => <option key={s} value={s} />)}
                  </datalist>
                )}
              </div>
              <div className="field" style={{ marginBottom: '.65rem' }}>
                <label htmlFor="send-minutes-title">Agenda Item Title (required)</label>
                <input
                  id="send-minutes-title"
                  required
                  value={sendTitle}
                  onChange={(e) => setSendTitle(e.target.value)}
                />
              </div>
              <div className="field" style={{ marginBottom: '.75rem' }}>
                <label htmlFor="send-minutes-motion">Recommended Motion</label>
                <input
                  id="send-minutes-motion"
                  value={sendMotion}
                  onChange={(e) => setSendMotion(e.target.value)}
                />
              </div>
              <div className="actions">
                <BusyButton type="submit" className="btn sm primary" busy={sendingApproval || !targetAgendaId}>
                  {sendingApproval ? 'Sending…' : 'Add to Agenda'}
                </BusyButton>
                <button type="button" className="btn sm" onClick={() => setSendModalOpen(false)}>Cancel</button>
              </div>
              <FormError error={sendErr} fields={{ target_agenda_id: 'send-minutes-target', section: 'send-minutes-section', title: 'send-minutes-title', recommended_motion: 'send-minutes-motion' }} />
            </form>
          </div>
        </ModalDialog>
      )}

      {showOrdinances && (
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Ordinance &amp; Resolution Passage History</h3>
          {ordinancesErr ? (
            <LoadError message={ordinancesErr} onRetry={loadOrdinances} />
          ) : !ordinances.length ? (
            <EmptyState>No ordinances or resolutions recorded yet.</EmptyState>
          ) : (
            <div role="region" tabIndex={0} aria-label="Ordinance & Resolution Passage History" style={{ overflowX: 'auto' }}>
            <DataTable aria-label="Ordinance & Resolution Passage History">
              <thead>
                <tr><th scope="col">Ord / Res #</th><th scope="col">Title</th><th scope="col">Meeting</th><th scope="col">Motion / Second</th><th scope="col">Vote</th><th scope="col">Action</th></tr>
              </thead>
              <tbody>
                {ordinances.map((o) => (
                  <tr key={o.item_id}>
                    <td><strong>{o.ordinance_number || '—'}</strong></td>
                    <td>{o.title}</td>
                    <td>{formatDateOnly(o.meeting_date, '—')} · {o.body}</td>
                    <td>{[o.minutes_motion_by, o.minutes_second_by].filter(Boolean).join(' / ') || '—'}</td>
                    <td>{o.minutes_vote || '—'}</td>
                    <td><span className="badge">{o.minutes_action || 'Pending'}</span></td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
            </div>
          )}
        </div>
      )}

      {rosterErr && <LoadError message={`Council roster: ${rosterErr}`} onRetry={loadRoster} />}
      {!items.length ? (
        <div className="card muted">No agenda items yet.</div>
      ) : items.map(item => {
        const sec = (item.section || '').trim();
        const showSec = sec && sec !== lastSec;
        lastSec = sec;
        return (
          <React.Fragment key={item.id}>
            {showSec && (
              <div style={{ fontSize: '.82rem', fontWeight: 700, letterSpacing: '.04em', textTransform: 'uppercase', color: 'var(--cd-blue-900)', margin: '1rem 0 .4rem', paddingLeft: '.25rem', borderLeft: '3px solid var(--cd-blue-700)' }}>
                {sec}
              </div>
            )}
            <ItemMinutesCard agendaId={agenda.id} item={item} rosterMembers={rosterMembers} onSaved={onAgendaUpdated} />
          </React.Fragment>
        );
      })}
    </div>
  );
}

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

import React, { useEffect, useState } from 'react';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import ModalDialog from '../../core/ModalDialog.jsx';
import { api } from '../../core/api.js';

function computeRollCallSummary(rollCall) {
  let ayes = 0;
  let nays = 0;
  let abstains = 0;
  let absents = 0;
  for (const r of rollCall || []) {
    if (r.vote === 'aye') ayes += 1;
    else if (r.vote === 'nay') nays += 1;
    else if (r.vote === 'abstain') abstains += 1;
    else if (r.vote === 'absent') absents += 1;
  }
  const parts = [`${ayes}-${nays}`];
  if (abstains > 0) parts.push(`${abstains} Abstain`);
  if (absents > 0) parts.push(`${absents} Absent`);
  const tally = ayes + nays + abstains > 0 ? parts.join(' · ') : '';
  const defaultAction = ayes + nays > 0 ? (ayes > nays ? 'Passed' : 'Failed') : '';
  return { tally, defaultAction };
}

function ItemMinutesCard({ agendaId, item, rosterMembers, onSaved }) {
  const [action, setAction] = useState(item.minutes_action || '');
  const [motionBy, setMotionBy] = useState(item.minutes_motion_by || '');
  const [secondBy, setSecondBy] = useState(item.minutes_second_by || '');
  const [vote, setVote] = useState(item.minutes_vote || '');
  const [notes, setNotes] = useState(item.minutes_notes || '');
  const [ordinanceNum, setOrdinanceNum] = useState(item.ordinance_number || '');
  const [rollCall, setRollCall] = useState(Array.isArray(item.minutes_roll_call) ? item.minutes_roll_call : []);
  const [newMember, setNewMember] = useState('');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState({ text: '', isError: false });

  useEffect(() => {
    setAction(item.minutes_action || '');
    setMotionBy(item.minutes_motion_by || '');
    setSecondBy(item.minutes_second_by || '');
    setVote(item.minutes_vote || '');
    setNotes(item.minutes_notes || '');
    setOrdinanceNum(item.ordinance_number || '');
    const existing = Array.isArray(item.minutes_roll_call) ? item.minutes_roll_call : [];
    if (existing.length > 0) {
      setRollCall(existing);
    } else if (rosterMembers && rosterMembers.length > 0) {
      setRollCall(rosterMembers.map((m) => ({ member: m, vote: '' })));
    } else {
      setRollCall([]);
    }
  }, [item, rosterMembers]);

  function setMemberVote(memberName, nextVote) {
    const nextRc = rollCall.some((r) => r.member === memberName)
      ? rollCall.map((r) => (r.member === memberName ? { ...r, vote: r.vote === nextVote ? '' : nextVote } : r))
      : [...rollCall, { member: memberName, vote: nextVote }];
    setRollCall(nextRc);
    const { tally, defaultAction } = computeRollCallSummary(nextRc);
    if (tally) setVote(tally);
    if (!action && defaultAction) setAction(defaultAction);
  }

  function addMemberToRollCall() {
    const m = newMember.trim();
    if (!m) return;
    if (!rollCall.some((r) => r.member.toLowerCase() === m.toLowerCase())) {
      setRollCall((prev) => [...prev, { member: m, vote: '' }]);
    }
    setNewMember('');
  }

  const handleSubmit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setMsg({ text: '', isError: false });
    try {
      const cleanedRc = rollCall.filter((r) => r.member && r.vote);
      const updated = await api(`/api/agendas/${agendaId}/items/${item.id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          minutes_action: action.trim(),
          minutes_motion_by: motionBy.trim(),
          minutes_second_by: secondBy.trim(),
          minutes_vote: vote.trim(),
          minutes_notes: notes.trim(),
          ordinance_number: ordinanceNum.trim(),
          minutes_roll_call: cleanedRc,
        }),
      });
      onSaved?.(updated);
      setMsg({ text: 'Saved.', isError: false });
    } catch (err) {
      setMsg({ text: err.message, isError: true });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="card">
      <div className="between" style={{ marginBottom: '.65rem', gap: '.5rem', flexWrap: 'wrap' }}>
        <h3 style={{ margin: 0, fontSize: '1rem' }}>{item.position}. {item.title}</h3>
        <div style={{ display: 'flex', alignItems: 'center', gap: '.4rem' }}>
          <label htmlFor={`agendaminutestab-ord-res-${item.id}`} className="muted" style={{ fontSize: '.8rem' }}>Ord / Res #:</label>
          <input id={`agendaminutestab-ord-res-${item.id}`}
            style={{ width: 150 }}
            placeholder="e.g. Ord. 2026-04"
            value={ordinanceNum}
            onChange={(e) => setOrdinanceNum(e.target.value)}
          />
        </div>
      </div>
      <form onSubmit={handleSubmit}>
        <div className="row" style={{ marginBottom: '.6rem' }}>
          <div className="field" style={{ minWidth: '150px', flex: 1 }}>
            <label htmlFor={`agendaminutestab-action-taken-${item.id}`}>Action Taken</label>
            <input id={`agendaminutestab-action-taken-${item.id}`} list="minutes-action-datalist" placeholder="e.g. Passed / Approved" value={action} onChange={(e) => setAction(e.target.value)} />
          </div>
          <div className="field" style={{ minWidth: '150px', flex: 1 }}>
            <label htmlFor={`agendaminutestab-motion-by-${item.id}`}>Motion By</label>
            <input id={`agendaminutestab-motion-by-${item.id}`} placeholder="e.g. Councilmember Lee" value={motionBy} onChange={(e) => setMotionBy(e.target.value)} />
          </div>
          <div className="field" style={{ minWidth: '150px', flex: 1 }}>
            <label htmlFor={`agendaminutestab-seconded-by-${item.id}`}>Seconded By</label>
            <input id={`agendaminutestab-seconded-by-${item.id}`} placeholder="e.g. Councilmember Patel" value={secondBy} onChange={(e) => setSecondBy(e.target.value)} />
          </div>
          <div className="field" style={{ minWidth: '150px', flex: 1 }}>
            <label htmlFor={`agendaminutestab-vote-tally-${item.id}`}>Vote Tally</label>
            <input id={`agendaminutestab-vote-tally-${item.id}`} placeholder="e.g. 5-0" value={vote} onChange={(e) => setVote(e.target.value)} />
          </div>
        </div>

        <div style={{ marginBottom: '.65rem', padding: '.6rem', border: '1px solid #e2e8f0', borderRadius: 6, background: '#f8fafc' }}>
          <div className="between" style={{ marginBottom: '.4rem', flexWrap: 'wrap', gap: '.4rem' }}>
            <strong style={{ fontSize: '.86rem' }}>Roll-Call Votes</strong>
            <div style={{ display: 'flex', gap: '.35rem' }}>
              <input aria-label="Add councilmember"
                style={{ width: 180 }}
                placeholder="Add councilmember…"
                value={newMember}
                onChange={(e) => setNewMember(e.target.value)}
                onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); addMemberToRollCall(); } }}
              />
              <button type="button" className="btn sm" onClick={addMemberToRollCall}>+ Member</button>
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
                      ['aye', 'Aye', '#15803d'],
                      ['nay', 'Nay', '#b91c1c'],
                      ['abstain', 'Abstain', '#b45309'],
                      ['absent', 'Absent', '#475569'],
                    ].map(([vk, lbl, clr]) => {
                      const active = rc.vote === vk;
                      return (
                        <button
                          key={vk}
                          type="button"
                          className="btn sm"
                          aria-pressed={active}
                          onClick={() => setMemberVote(rc.member, vk)}
                          style={{
                            background: active ? clr : '#fff',
                            color: active ? '#fff' : '#334155',
                            borderColor: active ? clr : '#64748b',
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
          <textarea id={`agendaminutestab-minutes-discussion-notes-${item.id}`} rows={2} placeholder="Summary of discussion, public comment, or conditions..." value={notes} onChange={(e) => setNotes(e.target.value)} />
        </div>
        <div className="actions">
          <button type="submit" className="btn sm primary" disabled={busy}>Save Item Minutes</button>
          {msg.text && <span role={msg.isError ? 'alert' : 'status'} className={msg.isError ? 'error-msg' : 'ok-msg'} style={{ margin: 0 }}>{msg.text}</span>}
        </div>
      </form>
    </div>
  );
}

export default function AgendaMinutesTab({ agenda, onAgendaUpdated, onReload, onNavigate }) {
  const [attendance, setAttendance] = useState(agenda.minutes_attendance || '');
  const [notes, setNotes] = useState(agenda.minutes_notes || '');
  const [minutesStatus, setMinutesStatus] = useState(agenda.minutes_status || 'draft');
  const [rosterMembers, setRosterMembers] = useState([]);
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

  useEffect(() => {
    api('/api/agendas/council-members')
      .then((d) => setRosterMembers(d.members || []))
      .catch(() => setRosterMembers([]));
  }, []);

  useEffect(() => {
    setAttendance(agenda.minutes_attendance || '');
    setNotes(agenda.minutes_notes || '');
    setMinutesStatus(agenda.minutes_status || 'draft');
    setMsg({ text: '', isError: false });
  }, [agenda]);

  async function openSendForApprovalModal() {
    setSendModalOpen(true);
    const datePart = agenda.meeting_date ? ` (${agenda.meeting_date})` : '';
    setSendTitle(`Approve Minutes — ${agenda.title}${datePart}`);
    setSendMotion(`Approve the minutes of ${agenda.title}${datePart} as presented.`);
    setMsg({ text: '', isError: false });
    try {
      const [ags, prefs] = await Promise.all([
        api('/api/agendas'),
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
      setMsg({ text: err.message || 'Could not load target agendas', isError: true });
    }
  }

  async function handleSendForApproval(e) {
    e.preventDefault();
    if (!targetAgendaId) return;
    setSendingApproval(true);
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
    } catch (err) {
      setMsg({ text: err.message || 'Failed to send minutes to agenda', isError: true });
    } finally {
      setSendingApproval(false);
    }
  }

  async function handleGenerateDraft() {
    setGenerating(true);
    setMsg({ text: '', isError: false });
    try {
      const updated = await api(`/api/agendas/${agenda.id}/generate-minutes-draft`, { method: 'POST' });
      onAgendaUpdated?.(updated);
      setNotes(updated.minutes_notes || '');
      setMinutesStatus(updated.minutes_status || 'draft');
      setMsg({ text: 'Auto-generated draft minutes from motions and roll-call votes.', isError: false });
    } catch (err) {
      setMsg({ text: err.message, isError: true });
    } finally {
      setGenerating(false);
    }
  }

  async function toggleOrdinances() {
    const next = !showOrdinances;
    setShowOrdinances(next);
    if (next) {
      try {
        const d = await api('/api/agendas/ordinance-history');
        setOrdinances(d.items || []);
      } catch {
        setOrdinances([]);
      }
    }
  }

  async function handleUploadMinutesPdf(file) {
    if (!file) return;
    setUploadingMinutes(true);
    setMsg({ text: '', isError: false });
    const fd = new FormData();
    fd.append('file', file);
    try {
      const res = await fetch(`/api/agendas/${agenda.id}/minutes-pdf`, {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'X-Requested-With': 'fetch' },
        body: fd,
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || 'Upload failed');
      }
      const data = await res.json();
      if (onReload) {
        await onReload();
      } else {
        onAgendaUpdated?.({ ...agenda, ...data });
      }
      setMsg({ text: `Uploaded pre-made minutes PDF (${file.name}).`, isError: false });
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
    setMsg({ text: '', isError: false });
    try {
      const updated = await api(`/api/agendas/${agenda.id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          minutes_attendance: attendance.trim(),
          minutes_notes: notes.trim(),
          minutes_status: minutesStatus,
        }),
      });
      onAgendaUpdated?.(updated);
      setMsg({ text: 'Saved.', isError: false });
    } catch (err) {
      setMsg({ text: err.message, isError: true });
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
            <span className={`badge ${minutesStatus === 'approved' ? 'active' : 'draft'}`}>
              {minutesStatus === 'approved' ? 'Approved Minutes' : 'Draft (PDF Watermarked)'}
            </span>
          </div>
        </div>
        <form onSubmit={handleMetaSave}>
          <div className="field" style={{ marginBottom: '.65rem', maxWidth: 360 }}>
            <label htmlFor="minutes-status">Minutes Approval Status</label>
            <select id="minutes-status" value={minutesStatus} onChange={(e) => setMinutesStatus(e.target.value)}>
              <option value="draft">Draft (adds diagonal DRAFT watermark to PDF)</option>
              <option value="approved">Approved (final public minutes, no watermark)</option>
            </select>
          </div>
          <div className="field" style={{ marginBottom: '.65rem' }}>
            <label htmlFor="minutes-attendance">Attendance / Roll Call</label>
            <textarea id="minutes-attendance" rows={2} placeholder="Present: Mayor, Councilmembers... Absent: ..." value={attendance} onChange={(e) => setAttendance(e.target.value)} />
          </div>
          <div className="field" style={{ marginBottom: '.65rem' }}>
            <label htmlFor="minutes-notes">General Meeting Notes / Call to Order &amp; Adjournment</label>
            <textarea id="minutes-notes" rows={2} placeholder="Called to order at 6:30 PM; adjourned at 8:15 PM." value={notes} onChange={(e) => setNotes(e.target.value)} />
          </div>
          <div className="actions" style={{ flexWrap: 'wrap' }}>
            <button type="submit" className="btn sm primary">Save Attendance &amp; Notes</button>
            <button type="button" className="btn sm" onClick={handleGenerateDraft} disabled={generating}>
              {generating ? 'Generating…' : 'Auto-Generate Draft Minutes'}
            </button>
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
                disabled={uploadingMinutes}
                onChange={async (e) => {
                  const file = e.target.files?.[0];
                  e.target.value = '';
                  await handleUploadMinutesPdf(file);
                }}
              />
            </label>
            {agenda.has_uploaded_minutes && (
              <button
                type="button"
                className="btn sm danger"
                disabled={uploadingMinutes}
                onClick={handleRevertMinutesPdf}
              >
                Revert to Generated Minutes ({agenda.uploaded_minutes_name || 'PDF'})
              </button>
            )}
            {msg.text && (
              <span role={msg.isError ? 'alert' : 'status'} className={msg.isError ? 'error-msg' : 'ok-msg'} style={{ margin: 0 }}>
                {msg.text}
                {!msg.isError && sentTargetInfo?.target_agenda_id && (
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
        </form>
      </div>

      {sendModalOpen && (
        <ModalDialog className="modal-backdrop" ariaLabel="Send Minutes to Agenda for Approval" onClose={() => setSendModalOpen(false)}>
          <div className="modal-card" style={{ maxWidth: 520, width: '94vw' }}>
            <div className="between" style={{ marginBottom: '.65rem' }}>
              <h3 style={{ margin: 0 }}>Send Minutes to Agenda for Approval</h3>
              <button type="button" className="btn sm" onClick={() => setSendModalOpen(false)}>Close</button>
            </div>
            <p className="muted" style={{ marginTop: 0, fontSize: '.86rem' }}>
              Creates an agenda item on the selected meeting and attaches the current minutes PDF for council/board approval.
            </p>
            <form onSubmit={handleSendForApproval}>
              <div className="field" style={{ marginBottom: '.65rem' }}>
                <label htmlFor="send-minutes-target">Target Agenda *</label>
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
                        {a.title}{a.meeting_date ? ` (${a.meeting_date})` : ''}{a.status ? ` — ${a.status}` : ''}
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
                <label htmlFor="send-minutes-title">Agenda Item Title *</label>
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
                <button type="submit" className="btn sm primary" disabled={sendingApproval || !targetAgendaId}>
                  {sendingApproval ? 'Sending…' : 'Add to Agenda'}
                </button>
                <button type="button" className="btn sm" onClick={() => setSendModalOpen(false)}>Cancel</button>
              </div>
            </form>
          </div>
        </ModalDialog>
      )}

      {showOrdinances && (
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Ordinance &amp; Resolution Passage History</h3>
          {!ordinances.length ? (
            <p className="muted" style={{ margin: 0 }}>No ordinances or resolutions recorded yet.</p>
          ) : (
            <div role="region" tabIndex={0} aria-label="Ordinance & Resolution Passage History" style={{ overflowX: 'auto' }}>
            <table aria-label="Ordinance & Resolution Passage History">
              <thead>
                <tr><th scope="col">Ord / Res #</th><th scope="col">Title</th><th scope="col">Meeting</th><th scope="col">Motion / Second</th><th scope="col">Vote</th><th scope="col">Action</th></tr>
              </thead>
              <tbody>
                {ordinances.map((o) => (
                  <tr key={o.item_id}>
                    <td><strong>{o.ordinance_number || '—'}</strong></td>
                    <td>{o.title}</td>
                    <td>{o.meeting_date || '—'} · {o.body}</td>
                    <td>{[o.minutes_motion_by, o.minutes_second_by].filter(Boolean).join(' / ') || '—'}</td>
                    <td>{o.minutes_vote || '—'}</td>
                    <td><span className="badge">{o.minutes_action || 'Pending'}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
            </div>
          )}
        </div>
      )}

      {!items.length ? (
        <div className="card muted">No agenda items yet.</div>
      ) : items.map(item => {
        const sec = (item.section || '').trim();
        const showSec = sec && sec !== lastSec;
        lastSec = sec;
        return (
          <React.Fragment key={item.id}>
            {showSec && (
              <div style={{ fontSize: '.82rem', fontWeight: 700, letterSpacing: '.04em', textTransform: 'uppercase', color: '#1e3a8a', margin: '1rem 0 .4rem', paddingLeft: '.25rem', borderLeft: '3px solid #1d4ed8' }}>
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

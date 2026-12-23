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
import { formatApiError } from '../core/api.js';
import ModalDialog from '../core/ModalDialog.jsx';
import { publicRequest } from '../core/publicRequest.js';

function voteStyle(vote) {
  const v = String(vote || '').toLowerCase();
  if (v === 'aye') return { bg: '#dcfce7', color: '#166534', border: '#16a34a', label: 'AYE' };
  if (v === 'nay') return { bg: '#fee2e2', color: '#991b1b', border: '#dc2626', label: 'NAY' };
  if (v === 'abstain') return { bg: '#fef3c7', color: '#92400e', border: '#d97706', label: 'ABSTAIN' };
  if (v === 'absent') return { bg: '#334155', color: '#f1f5f9', border: '#94a3b8', label: 'ABSENT' };
  return { bg: '#1e293b', color: '#e2e8f0', border: '#94a3b8', label: 'PENDING' };
}

function snapshot(board) {
  const item = board.active_item;
  const votes = {};
  for (const rc of item?.minutes_roll_call || []) votes[rc.member] = voteStyle(rc.vote).label.toLowerCase();
  const tally = item?.tally || {};
  return {
    item: item ? `${item.position}|${item.title}` : '',
    label: item ? `item ${item.position}: ${item.title}` : '',
    votes,
    tally: `${tally.aye || 0} aye, ${tally.nay || 0} nay, ${tally.abstain || 0} abstain`,
    speaker: board.active_speaker?.speaker_name || '',
    vote: item?.minutes_vote || '',
  };
}

function describeChanges(prev, next) {
  if (!prev) return '';
  const parts = [];
  const moved = prev.item !== next.item;
  if (moved && next.label) parts.push(`Now on ${next.label}.`);
  if (!moved) {
    for (const [member, vote] of Object.entries(next.votes)) {
      if (vote !== 'pending' && prev.votes[member] !== vote) parts.push(`${member} voted ${vote}.`);
    }
    if (prev.tally !== next.tally) parts.push(`Tally: ${next.tally}.`);
    if (next.vote && prev.vote !== next.vote) parts.push(`Result: ${next.vote}.`);
  }
  if (next.speaker && prev.speaker !== next.speaker) parts.push(`Now speaking: ${next.speaker}.`);
  return parts.join(' ');
}

export default function LiveVotingBoardModal({ agendaId, open, onClose }) {
  const [board, setBoard] = useState(null);
  const [error, setError] = useState('');
  const [paused, setPaused] = useState(false);

  const requestRef = useRef(0);
  const [announcement, setAnnouncement] = useState('');
  const seenRef = useRef(null);

  const loadBoard = useCallback(async () => {
    if (!agendaId) return;
    const request = ++requestRef.current;
    try {
      const r = await publicRequest(`/api/agendas/public/${agendaId}/live-board`);
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(formatApiError(d, 'Live board unavailable'));
      if (request !== requestRef.current) return;
      setBoard(d);
      setError('');
    } catch (err) {
      if (request !== requestRef.current) return;
      setError(err.message || 'Unable to load live voting board');
    }
  }, [agendaId]);

  useEffect(() => {
    if (!open || !agendaId) return undefined;
    loadBoard();
    if (paused) return undefined;
    const timer = setInterval(() => {
      if (typeof document !== 'undefined' && document.hidden) return;
      loadBoard();
    }, 3000);
    return () => clearInterval(timer);
  }, [open, agendaId, paused, loadBoard]);

  useEffect(() => { setBoard(null); seenRef.current = null; setAnnouncement(''); }, [agendaId]);

  // One short message per change; Pause stops the updates and so the messages.
  useEffect(() => {
    if (!board) return;
    const next = snapshot(board);
    const message = describeChanges(seenRef.current, next);
    seenRef.current = next;
    if (message) setAnnouncement(message);
  }, [board]);

  if (!open) return null;

  const active = board?.active_item;
  const tally = active?.tally || { aye: 0, nay: 0, abstain: 0 };
  const rollCall = Array.isArray(active?.minutes_roll_call) ? active.minutes_roll_call : [];

  return (
    <ModalDialog
      className="modal-backdrop"
      ariaLabelledBy="live-voting-board-title"
      onClose={onClose}
    >
      <div
        className="modal-card lg"
        style={{
          background: '#0f172a',
          color: '#f8fafc',
          border: '1px solid #475569',
        }}
      >
      {/* Inside the dialog: regions outside an aria-modal dialog can be ignored. */}
      <div className="sr-only" role="status" data-testid="board-announcement">{announcement}</div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '.75rem', marginBottom: '1rem', flexWrap: 'wrap' }}>
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '.5rem' }}>
            <span
              style={{
                display: 'inline-block',
                width: 10,
                height: 10,
                borderRadius: '50%',
                background: board?.live_board_active ? '#22c55e' : '#94a3b8',
              }}
            />
            <span style={{ fontSize: '.78rem', textTransform: 'uppercase', letterSpacing: '.06em', color: '#94a3b8' }}>
              {board?.live_board_active ? 'Live Electronic Voting Board' : 'Meeting Board Preview'}
            </span>
          </div>
          <h2 id="live-voting-board-title" style={{ margin: '.15rem 0 0', color: '#fff', fontSize: '1.35rem' }}>
            {board?.agenda_title || 'Council Meeting'}
          </h2>
          {(board?.meeting_date || board?.meeting_time) && (
            <div style={{ color: '#94a3b8', fontSize: '.86rem' }}>
              {[board.meeting_date, board.meeting_time].filter(Boolean).join(' · ')}
            </div>
          )}
        </div>
        <div style={{ display: 'flex', gap: '.5rem', flexWrap: 'wrap' }}>
          <button
            type="button"
            className="btn sm"
            aria-pressed={paused}
            onClick={() => setPaused((v) => !v)}
          >
            {paused ? 'Resume Auto-Update' : 'Pause Auto-Update'}
          </button>
          <button type="button" className="btn sm" onClick={loadBoard}>Refresh</button>
          <button type="button" className="btn sm" onClick={onClose}>Close</button>
        </div>
      </div>

      {error && (
        <div role="alert" style={{ padding: '.6rem .8rem', background: '#450a0a', color: '#fecaca', borderRadius: 8, marginBottom: '.85rem' }}>
          {error}
        </div>
      )}

      {board && !board.live_board_active && !active?.minutes_vote && (
        <p style={{ margin: '0 0 .85rem', color: '#cbd5e1', fontSize: '.9rem' }}>
          Votes appear here while the clerk is broadcasting the meeting.
        </p>
      )}

      {active && (
        <div style={{ background: '#1e293b', borderRadius: '10px', padding: '1rem', marginBottom: '1rem', border: '1px solid #334155' }}>
          <div style={{ fontSize: '.78rem', color: '#94a3b8', textTransform: 'uppercase', letterSpacing: '.05em' }}>
            Item {active.position}{active.section ? ` · ${active.section}` : ''}
          </div>
          <h3 style={{ fontSize: '1.2rem', fontWeight: 700, color: '#fff', margin: '.2rem 0 0' }}>
            {active.title}
          </h3>
          {active.recommended_motion && (
            <div style={{ color: '#cbd5e1', fontSize: '.9rem', marginTop: '.35rem' }}>
              <strong>Motion:</strong> {active.recommended_motion}
            </div>
          )}

          {/* Large Tally Counters */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 92px), 1fr))', gap: '.75rem', marginTop: '.9rem' }}>
            <div style={{ background: '#14532d', borderRadius: '8px', padding: '.65rem', textAlign: 'center', border: '1px solid #22c55e' }}>
              <div style={{ fontSize: '.75rem', color: '#bbf7d0', fontWeight: 600 }}>AYE</div>
              <div style={{ fontSize: '2rem', fontWeight: 800, color: '#fff' }}>{tally.aye}</div>
            </div>
            <div style={{ background: '#7f1d1d', borderRadius: '8px', padding: '.65rem', textAlign: 'center', border: '1px solid #ef4444' }}>
              <div style={{ fontSize: '.75rem', color: '#fecaca', fontWeight: 600 }}>NAY</div>
              <div style={{ fontSize: '2rem', fontWeight: 800, color: '#fff' }}>{tally.nay}</div>
            </div>
            <div style={{ background: '#78350f', borderRadius: '8px', padding: '.65rem', textAlign: 'center', border: '1px solid #f59e0b' }}>
              <div style={{ fontSize: '.75rem', color: '#fde68a', fontWeight: 600 }}>ABSTAIN</div>
              <div style={{ fontSize: '2rem', fontWeight: 800, color: '#fff' }}>{tally.abstain}</div>
            </div>
          </div>

          {(active.minutes_action || active.minutes_vote || active.minutes_motion_by) && (
            <div style={{ marginTop: '.75rem', fontSize: '.9rem', color: '#e2e8f0', display: 'flex', gap: '1rem', flexWrap: 'wrap' }}>
              {active.minutes_action && <span><strong>Action:</strong> {active.minutes_action}</span>}
              {active.minutes_vote && <span><strong>Vote:</strong> {active.minutes_vote}</span>}
              {active.minutes_motion_by && <span><strong>Motion:</strong> {active.minutes_motion_by}</span>}
              {active.minutes_second_by && <span><strong>Second:</strong> {active.minutes_second_by}</span>}
            </div>
          )}

          {rollCall.length > 0 && (
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(min(100%, 170px), 1fr))', gap: '.5rem', marginTop: '.85rem' }}>
              {rollCall.map((rc, idx) => {
                const st = voteStyle(rc.vote);
                return (
                  <div
                    key={`${rc.member}-${idx}`}
                    style={{
                      background: st.bg,
                      color: st.color,
                      border: `1px solid ${st.border}`,
                      borderRadius: '8px',
                      padding: '.5rem .65rem',
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'center',
                      fontWeight: 600,
                      fontSize: '.86rem',
                    }}
                  >
                    <span>{rc.member}</span>
                    <span>{st.label}</span>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* Public Speaker Floor */}
      <div style={{ background: '#1e293b', borderRadius: '10px', padding: '.85rem 1rem', border: '1px solid #334155' }}>
        <div style={{ fontSize: '.78rem', color: '#94a3b8', textTransform: 'uppercase', letterSpacing: '.05em', marginBottom: '.45rem' }}>
          Public Comment Speaker Queue
        </div>
        {board?.active_speaker ? (
          <div style={{ padding: '.55rem .75rem', background: '#1d4ed8', borderRadius: '8px', color: '#fff', marginBottom: '.5rem' }}>
            <strong>Speaking Now:</strong> {board.active_speaker.speaker_name}
            {board.active_speaker.organization ? ` (${board.active_speaker.organization})` : ''}
            {board.active_speaker.item_title ? ` — ${board.active_speaker.item_title}` : ''}
          </div>
        ) : (
          <div style={{ color: '#94a3b8', fontSize: '.86rem', marginBottom: '.4rem' }}>No speaker currently at the podium.</div>
        )}
        {(board?.waiting_speakers || []).length > 0 && (
          <div style={{ display: 'flex', gap: '.45rem', flexWrap: 'wrap', fontSize: '.82rem', color: '#cbd5e1' }}>
            <span style={{ color: '#94a3b8' }}>Up next:</span>
            {board.waiting_speakers.slice(0, 6).map((s, i) => (
              <span key={s.id} style={{ background: '#0f172a', padding: '.2rem .5rem', borderRadius: '999px', border: '1px solid #334155' }}>
                {i + 1}. {s.speaker_name}
              </span>
            ))}
          </div>
        )}
      </div>
      </div>
    </ModalDialog>
  );
}

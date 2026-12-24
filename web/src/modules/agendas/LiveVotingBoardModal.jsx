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
import { formatApiError } from '../../core/api.js';
import ModalDialog from '../../core/ModalDialog.jsx';
import { publicRequest } from '../../core/publicRequest.js';

function voteStyle(vote) {
  const v = String(vote || '').toLowerCase();
  if (v === 'aye') return { bg: 'var(--cd-green-100)', color: 'var(--cd-green-800)', border: 'var(--cd-green-600)', label: 'AYE' };
  if (v === 'nay') return { bg: 'var(--cd-red-100)', color: 'var(--cd-red-800)', border: 'var(--cd-red-600)', label: 'NAY' };
  if (v === 'abstain') return { bg: 'var(--cd-amber-100)', color: 'var(--cd-amber-800)', border: 'var(--cd-amber-600)', label: 'ABSTAIN' };
  if (v === 'absent') return { bg: 'var(--cd-slate-700)', color: 'var(--cd-slate-100)', border: 'var(--cd-slate-400)', label: 'ABSENT' };
  return { bg: 'var(--cd-slate-800)', color: 'var(--cd-slate-200)', border: 'var(--cd-slate-400)', label: 'PENDING' };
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
        className="modal-card lg u-bg-slate-900 u-text-slate-50 u-border-1px-solid-slate-600"
      >
      {/* Inside the dialog: regions outside an aria-modal dialog can be ignored. */}
      <div className="sr-only" role="status" data-testid="board-announcement">{announcement}</div>
      <div className="u-display-flex u-justify-space-between u-items-center u-gap-75 u-mb-100 u-wrap-wrap">
        <div>
          <div className="u-display-flex u-items-center u-gap-50">
            <span
              style={{
                display: 'inline-block',
                width: 10,
                height: 10,
                borderRadius: '50%',
                background: board?.live_board_active ? 'var(--cd-green-500)' : 'var(--cd-slate-400)',
              }}
            />
            <span className="u-fs-80 u-text-transform-uppercase u-tracking-p06em u-text-slate-400">
              {board?.live_board_active ? 'Live Electronic Voting Board' : 'Meeting Board Preview'}
            </span>
          </div>
          <h2 id="live-voting-board-title" className="u-m-p25rem-0-0 u-text-white u-fs-125">
            {board?.agenda_title || 'Council Meeting'}
          </h2>
          {(board?.meeting_date || board?.meeting_time) && (
            <div className="u-text-slate-400 u-fs-85">
              {[board.meeting_date, board.meeting_time].filter(Boolean).join(' · ')}
            </div>
          )}
        </div>
        <div className="u-display-flex u-gap-50 u-wrap-wrap">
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
        <div role="alert" className="u-p-p5rem-p75rem u-bg-red-950 u-text-red-200 u-radius-8px u-mb-75">
          {error}
        </div>
      )}

      {board && !board.live_board_active && !active?.minutes_vote && (
        <p className="u-m-0-0-p75rem u-text-slate-300 u-fs-90">
          Votes appear here while the clerk is broadcasting the meeting.
        </p>
      )}

      {active && (
        <div className="u-bg-slate-800 u-p-100 u-mb-100 u-border-1px-solid-slate-700">
          <div className="u-fs-80 u-text-slate-400 u-text-transform-uppercase u-tracking-p05em">
            Item {active.position}{active.section ? ` · ${active.section}` : ''}
          </div>
          <h3 className="u-fs-125 u-fw-700 u-text-white u-m-p25rem-0-0">
            {active.title}
          </h3>
          {active.recommended_motion && (
            <div className="u-text-slate-300 u-fs-90 u-mt-25">
              <strong>Motion:</strong> {active.recommended_motion}
            </div>
          )}

          {/* Large Tally Counters */}
          <div className="u-display-grid u-cols-repeat-auto-fit-minmax-min-100pct-92px-1fr u-gap-75 u-mt-100">
            <div className="u-bg-green-900 u-p-75 u-text-align-center u-border-1px-solid-green-500">
              <div className="u-fs-75 u-text-green-200 u-fw-600">AYE</div>
              <div className="u-fs-200 u-fw-800 u-text-white">{tally.aye}</div>
            </div>
            <div className="u-bg-red-900 u-p-75 u-text-align-center u-border-1px-solid-red-500">
              <div className="u-fs-75 u-text-red-200 u-fw-600">NAY</div>
              <div className="u-fs-200 u-fw-800 u-text-white">{tally.nay}</div>
            </div>
            <div className="u-bg-amber-900 u-p-75 u-text-align-center u-border-1px-solid-amber-500">
              <div className="u-fs-75 u-text-amber-200 u-fw-600">ABSTAIN</div>
              <div className="u-fs-200 u-fw-800 u-text-white">{tally.abstain}</div>
            </div>
          </div>

          {(active.minutes_action || active.minutes_vote || active.minutes_motion_by) && (
            <div className="u-mt-75 u-fs-90 u-text-slate-200 u-display-flex u-gap-100 u-wrap-wrap">
              {active.minutes_action && <span><strong>Action:</strong> {active.minutes_action}</span>}
              {active.minutes_vote && <span><strong>Vote:</strong> {active.minutes_vote}</span>}
              {active.minutes_motion_by && <span><strong>Motion:</strong> {active.minutes_motion_by}</span>}
              {active.minutes_second_by && <span><strong>Second:</strong> {active.minutes_second_by}</span>}
            </div>
          )}

          {rollCall.length > 0 && (
            <div className="u-display-grid u-cols-repeat-auto-fill-minmax-min-100pct-170px-1fr u-gap-50 u-mt-75">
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
      <div className="u-bg-slate-800 u-p-p75rem-1rem u-border-1px-solid-slate-700">
        <div className="u-fs-80 u-text-slate-400 u-text-transform-uppercase u-tracking-p05em u-mb-50">
          Public Comment Speaker Queue
        </div>
        {board?.active_speaker ? (
          <div className="u-p-p5rem-p75rem u-bg-blue-700 u-radius-8px u-text-white u-mb-50">
            <strong>Speaking Now:</strong> {board.active_speaker.speaker_name}
            {board.active_speaker.organization ? ` (${board.active_speaker.organization})` : ''}
            {board.active_speaker.item_title ? ` — ${board.active_speaker.item_title}` : ''}
          </div>
        ) : (
          <div className="u-text-slate-400 u-fs-85 u-mb-50">No speaker currently at the podium.</div>
        )}
        {(board?.waiting_speakers || []).length > 0 && (
          <div className="u-display-flex u-gap-50 u-wrap-wrap u-fs-80 u-text-slate-300">
            <span className="u-text-slate-400">Up next:</span>
            {board.waiting_speakers.slice(0, 6).map((s, i) => (
              <span key={s.id} className="u-bg-slate-900 u-p-p25rem-p5rem u-border-1px-solid-slate-700">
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

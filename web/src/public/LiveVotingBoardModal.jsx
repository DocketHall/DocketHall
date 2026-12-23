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
  if (v === 'aye') return { bg: 'var(--c-green-100)', color: 'var(--c-green-800)', border: 'var(--c-green-600)', label: 'AYE' };
  if (v === 'nay') return { bg: 'var(--c-red-100)', color: 'var(--c-red-800)', border: 'var(--c-red-600)', label: 'NAY' };
  if (v === 'abstain') return { bg: 'var(--c-amber-100)', color: 'var(--c-amber-800)', border: 'var(--c-amber-600)', label: 'ABSTAIN' };
  if (v === 'absent') return { bg: 'var(--c-slate-700)', color: 'var(--c-slate-100)', border: 'var(--c-slate-400)', label: 'ABSENT' };
  return { bg: 'var(--c-slate-800)', color: 'var(--c-slate-200)', border: 'var(--c-slate-400)', label: 'PENDING' };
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
        className="modal-card lg u-background-slate-900 u-color-slate-50 u-border-1px-solid-slate-600"
      >
      {/* Inside the dialog: regions outside an aria-modal dialog can be ignored. */}
      <div className="sr-only" role="status" data-testid="board-announcement">{announcement}</div>
      <div className="u-display-flex u-justify-content-space-between u-align-items-center u-gap-0p75rem u-margin-bottom-1rem u-flex-wrap-wrap">
        <div>
          <div className="u-display-flex u-align-items-center u-gap-0p5rem">
            <span
              className="u-display-inline-block u-width-10px u-height-10px u-border-radius-50pct" style={{ background: board?.live_board_active ? 'var(--c-green-500)' : 'var(--c-slate-400)' }}
            />
            <span className="u-font-size-0p78rem u-text-transform-uppercase u-letter-spacing-0p06em u-color-slate-400">
              {board?.live_board_active ? 'Live Electronic Voting Board' : 'Meeting Board Preview'}
            </span>
          </div>
          <h2 id="live-voting-board-title" className="u-margin-0p15rem-0-0 u-color-white u-font-size-1p35rem">
            {board?.agenda_title || 'Council Meeting'}
          </h2>
          {(board?.meeting_date || board?.meeting_time) && (
            <div className="u-color-slate-400 u-font-size-0p86rem">
              {[board.meeting_date, board.meeting_time].filter(Boolean).join(' · ')}
            </div>
          )}
        </div>
        <div className="u-display-flex u-gap-0p5rem u-flex-wrap-wrap">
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
        <div role="alert" className="u-padding-0p6rem-0p8rem u-background-red-950 u-color-red-200 u-border-radius-8px u-margin-bottom-0p85rem">
          {error}
        </div>
      )}

      {board && !board.live_board_active && !active?.minutes_vote && (
        <p className="u-margin-0-0-0p85rem u-color-slate-300 u-font-size-0p9rem">
          Votes appear here while the clerk is broadcasting the meeting.
        </p>
      )}

      {active && (
        <div style={{ background: 'var(--c-slate-800)', borderRadius: '10px', padding: '1rem', marginBottom: '1rem', border: '1px solid var(--c-slate-700)' }}>
          <div className="u-font-size-0p78rem u-color-slate-400 u-text-transform-uppercase u-letter-spacing-0p05em">
            Item {active.position}{active.section ? ` · ${active.section}` : ''}
          </div>
          <h3 className="u-font-size-1p2rem u-font-weight-700 u-color-white u-margin-0p2rem-0-0">
            {active.title}
          </h3>
          {active.recommended_motion && (
            <div className="u-color-slate-300 u-font-size-0p9rem u-margin-top-0p35rem">
              <strong>Motion:</strong> {active.recommended_motion}
            </div>
          )}

          {/* Large Tally Counters */}
          <div className="u-display-grid u-grid-template-columns-repeat-auto-fit-minmax-min-100pct-92px-1fr u-gap-0p75rem u-margin-top-0p9rem">
            <div style={{ background: 'var(--c-green-900)', borderRadius: '8px', padding: '.65rem', textAlign: 'center', border: '1px solid var(--c-green-500)' }}>
              <div className="u-font-size-0p75rem u-color-green-200 u-font-weight-600">AYE</div>
              <div className="u-font-size-2rem u-font-weight-800 u-color-white">{tally.aye}</div>
            </div>
            <div style={{ background: 'var(--c-red-900)', borderRadius: '8px', padding: '.65rem', textAlign: 'center', border: '1px solid var(--c-red-500)' }}>
              <div className="u-font-size-0p75rem u-color-red-200 u-font-weight-600">NAY</div>
              <div className="u-font-size-2rem u-font-weight-800 u-color-white">{tally.nay}</div>
            </div>
            <div style={{ background: 'var(--c-amber-900)', borderRadius: '8px', padding: '.65rem', textAlign: 'center', border: '1px solid var(--c-amber-500)' }}>
              <div className="u-font-size-0p75rem u-color-amber-200 u-font-weight-600">ABSTAIN</div>
              <div className="u-font-size-2rem u-font-weight-800 u-color-white">{tally.abstain}</div>
            </div>
          </div>

          {(active.minutes_action || active.minutes_vote || active.minutes_motion_by) && (
            <div className="u-margin-top-0p75rem u-font-size-0p9rem u-color-slate-200 u-display-flex u-gap-1rem u-flex-wrap-wrap">
              {active.minutes_action && <span><strong>Action:</strong> {active.minutes_action}</span>}
              {active.minutes_vote && <span><strong>Vote:</strong> {active.minutes_vote}</span>}
              {active.minutes_motion_by && <span><strong>Motion:</strong> {active.minutes_motion_by}</span>}
              {active.minutes_second_by && <span><strong>Second:</strong> {active.minutes_second_by}</span>}
            </div>
          )}

          {rollCall.length > 0 && (
            <div className="u-display-grid u-grid-template-columns-repeat-auto-fill-minmax-min-100pct-170px-1fr u-gap-0p5rem u-margin-top-0p85rem">
              {rollCall.map((rc, idx) => {
                const st = voteStyle(rc.vote);
                return (
                  <div
                    key={`${rc.member}-${idx}`}
                    className="u-padding-0p5rem-0p65rem-2 u-display-flex u-justify-content-space-between u-align-items-center u-font-weight-600 u-font-size-0p86rem" style={{ background: st.bg, color: st.color, border: `1px solid ${st.border}`, borderRadius: '8px' }}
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
      <div style={{ background: 'var(--c-slate-800)', borderRadius: '10px', padding: '.85rem 1rem', border: '1px solid var(--c-slate-700)' }}>
        <div className="u-font-size-0p78rem u-color-slate-400 u-text-transform-uppercase u-letter-spacing-0p05em u-margin-bottom-0p45rem">
          Public Comment Speaker Queue
        </div>
        {board?.active_speaker ? (
          <div className="u-padding-0p55rem-0p75rem u-background-blue-700 u-border-radius-8px u-color-white u-margin-bottom-0p5rem">
            <strong>Speaking Now:</strong> {board.active_speaker.speaker_name}
            {board.active_speaker.organization ? ` (${board.active_speaker.organization})` : ''}
            {board.active_speaker.item_title ? ` — ${board.active_speaker.item_title}` : ''}
          </div>
        ) : (
          <div className="u-color-slate-400 u-font-size-0p86rem u-margin-bottom-0p4rem">No speaker currently at the podium.</div>
        )}
        {(board?.waiting_speakers || []).length > 0 && (
          <div className="u-display-flex u-gap-0p45rem u-flex-wrap-wrap u-font-size-0p82rem u-color-slate-300">
            <span className="u-color-slate-400">Up next:</span>
            {board.waiting_speakers.slice(0, 6).map((s, i) => (
              <span key={s.id} style={{ background: 'var(--c-slate-900)', padding: '.2rem .5rem', borderRadius: '999px', border: '1px solid var(--c-slate-700)' }}>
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

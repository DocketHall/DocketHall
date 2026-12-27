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

import React from 'react';
import type { Dispatch, SetStateAction } from 'react';
import type { ReactNode } from 'react';
import type { LiveBoard } from '../types.js';
import { formatDateOnly, formatTime } from '../../../core/format.js';

interface BoardHeaderProps {
  title: ReactNode;
  board: LiveBoard | null;
  paused: boolean;
  setPaused: Dispatch<SetStateAction<boolean>>;
  loadBoard: () => void;
  onClose: () => void;
}

export default function BoardHeader({ title, board, paused, setPaused, loadBoard, onClose }: BoardHeaderProps) {
  return (
    <div className="between gap-below">
      <div>
        <div className="icon-row">
          <span
            style={{
              display: 'inline-block',
              width: 10,
              height: 10,
              borderRadius: '50%',
              background: board?.live_board_active ? 'var(--cd-green-500)' : 'var(--cd-slate-400)',
            }}
          />
          <span className="kicker">
            {board?.live_board_active ? 'Live Electronic Voting Board' : 'Meeting Board Preview'}
          </span>
        </div>
        {title}
        {(board?.meeting_date || board?.meeting_time) && (
          <div className="muted small-text">
            {[formatDateOnly(board.meeting_date), formatTime(board.meeting_time)].filter(Boolean).join(' · ')}
          </div>
        )}
      </div>
      <div className="cluster">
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

  );
}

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
import BusyButton from '../../../core/BusyButton.jsx';
import LoadError from '../../../core/LoadError.jsx';
import type { Dispatch, SetStateAction } from 'react';
import type { AgendaItem } from '../types.js';
import type useBroadcast from './useBroadcast.js';

interface MeetingControlsProps {
  items: AgendaItem[];
  idx: number;
  setIdx: Dispatch<SetStateAction<number>>;
  working: boolean;
  broadcasting: boolean;
  boardErr: ReturnType<typeof useBroadcast>['boardErr'];
  stampMeetingEvent: (label: string) => void;
  toggleBroadcast: () => void;
  setBoardOpen: Dispatch<SetStateAction<boolean>>;
  compileDraft: () => void;
  syncLiveBoard: ReturnType<typeof useBroadcast>['syncLiveBoard'];
}

/** The clerk's controls: the item stepper, meeting times, the public board and the minutes draft. */
export default function MeetingControls({
  items, idx, setIdx, working, broadcasting, boardErr, stampMeetingEvent, toggleBroadcast,
  setBoardOpen, compileDraft, syncLiveBoard,
}: MeetingControlsProps) {
  return (
    <div className="card">
      <div className="between">
        <div className="cluster-center">
          <BusyButton type="button" className="btn sm" unavailable={idx <= 0} onClick={() => setIdx((i) => Math.max(0, i - 1))}>
            &larr; Prev Item
          </BusyButton>
          <label className="cluster-center">Jump to agenda item <select
            value={idx}
            onChange={(e) => setIdx(Number(e.target.value))}
            className="fit-width excerpt"
          >
            {items.map((it, i) => (
              <option key={it.id} value={i}>
                {it.position}. {it.title}
              </option>
            ))}
          </select></label>
          <BusyButton type="button" className="btn sm" unavailable={idx >= items.length - 1} onClick={() => setIdx((i) => Math.min(items.length - 1, i + 1))}>
            Next Item &rarr;
          </BusyButton>
        </div>
        <div className="actions">
          <BusyButton type="button" className="btn sm" busy={working} onClick={() => stampMeetingEvent('Meeting called to order')}>
            Call to Order
          </BusyButton>
          <BusyButton type="button" className="btn sm" busy={working} onClick={() => stampMeetingEvent('Meeting adjourned')}>
            Adjourn
          </BusyButton>
          <BusyButton
            type="button"
            className={`btn sm${broadcasting ? ' active' : ''}`}
            aria-pressed={broadcasting}
            busy={working}
            onClick={toggleBroadcast}
          >
            {broadcasting ? '● Live Board On' : 'Broadcast Board'}
          </BusyButton>
          <button type="button" className="btn sm" onClick={() => setBoardOpen(true)}>
            Open Voting Board
          </button>
          <BusyButton
            type="button"
            className="btn sm primary"
            busy={working}
            onClick={compileDraft}
          >
            Compile Draft Minutes
          </BusyButton>
        </div>
      </div>
      {boardErr && (
        <LoadError message={`Live Voting Board: ${boardErr.message}`} onRetry={() => syncLiveBoard(boardErr.patch)} />
      )}
    </div>

  );
}

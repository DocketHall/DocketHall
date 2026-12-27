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
import Tag from '../../../core/Tag.jsx';
import type { LiveBoard } from '../types.js';

interface BoardSpeakersProps {
  board: LiveBoard | null;
}

export default function BoardSpeakers({ board }: BoardSpeakersProps) {
  return (
    <div className="box-pad surface gap-below">
      <div className="kicker gap-below">
        Public Comment Speaker Queue
      </div>
      {board?.active_speaker ? (
        <div className="box-pad-sm box-info gap-below-sm">
          <strong>Speaking Now:</strong> {board.active_speaker.speaker_name}
          {board.active_speaker.organization ? ` (${board.active_speaker.organization})` : ''}
          {board.active_speaker.item_title ? ` — ${board.active_speaker.item_title}` : ''}
        </div>
      ) : (
        <div className="muted small-text gap-below">No speaker currently at the podium.</div>
      )}
      {(board?.waiting_speakers || []).length > 0 && (
        <div className="cluster-center muted small-text">
          <span>Up next:</span>
          {/* The test above found speakers, so there is a board. */}
          {board!.waiting_speakers.slice(0, 6).map((s, i) => (
            <Tag key={s.id} >
              {i + 1}. {s.speaker_name}
            </Tag>
          ))}
        </div>
      )}
    </div>
  );
}

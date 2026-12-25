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
import ModalDialog from '../../core/ModalDialog.jsx';
import BoardActiveItem from './board/BoardActiveItem.jsx';
import BoardHeader from './board/BoardHeader.jsx';
import BoardSpeakers from './board/BoardSpeakers.jsx';
import useVotingBoard from './board/useVotingBoard.js';

interface LiveVotingBoardModalProps {
  agendaId: number | null;
  open: boolean;
  onClose: () => void;
}

export default function LiveVotingBoardModal({ agendaId, open, onClose }: LiveVotingBoardModalProps) {
  const { board, error, paused, setPaused, announcement, loadBoard } = useVotingBoard(agendaId, open);

  if (!open) return null;

  const active = board?.active_item;
  return (
    <ModalDialog
      className="modal-backdrop"
      ariaLabelledBy="live-voting-board-title"
      onClose={onClose}
    >
      <div
        className="modal-card lg"
      >
      {/* Inside the dialog: regions outside an aria-modal dialog can be ignored. */}
      <div className="sr-only" role="status" data-testid="board-announcement">{announcement}</div>
      <BoardHeader
        board={board}
        paused={paused}
        setPaused={setPaused}
        loadBoard={loadBoard}
        onClose={onClose}
        title={(
          <h2 id="live-voting-board-title" className="feature-title">
            {board?.agenda_title || 'Council Meeting'}
          </h2>
        )}
      />

      {error && (
        <div role="alert" className="box-pad box-error text-error gap-below">
          {error}
        </div>
      )}

      {board && !board.live_board_active && !active?.minutes_vote && (
        <p className="small-text gap-below">
          Votes appear here while the clerk is broadcasting the meeting.
        </p>
      )}

      {active && (
        <BoardActiveItem active={active} />
      )}

      {/* Public Speaker Floor */}
      <BoardSpeakers board={board} />
      </div>
    </ModalDialog>
  );
}

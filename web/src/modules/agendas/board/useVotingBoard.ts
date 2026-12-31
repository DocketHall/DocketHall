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

import { useEffect, useRef, useState } from 'react';
import { usePublicApi } from '../../../core/usePublicApi.js';
import { describeChanges, snapshot } from './boardChanges.js';
import type { LiveBoardOut } from '../../../core/apiTypes/index.js';

const EVERY_MS = 3000;

/** The board as the public sees it, asked for again and again while the dialog that shows it is open. */
export default function useVotingBoard(agendaId: number | null) {
  const [paused, setPaused] = useState(false);
  const { data: board = null, error: failed, loading, reload } = usePublicApi<LiveBoardOut>(
    agendaId ? `/api/agendas/public/${agendaId}/live-board` : null,
    { fallback: 'Live board unavailable', ...(!paused && { every: EVERY_MS }) },
  );

  // While it asks again after a failure the alert stays, so that it is not read out every time.
  const [error, setError] = useState('');
  if (!loading && error !== failed) setError(failed);

  const [announcement, setAnnouncement] = useState('');
  const seenRef = useRef<ReturnType<typeof snapshot> | null>(null);
  useEffect(() => { seenRef.current = null; setAnnouncement(''); }, [agendaId]);

  // One short message per change; Pause stops the updates and so the messages.
  useEffect(() => {
    if (!board) return;
    const next = snapshot(board);
    const message = describeChanges(seenRef.current, next);
    seenRef.current = next;
    if (message) setAnnouncement(message);
  }, [board]);

  const loadBoard = () => { if (agendaId) void reload(); };
  const togglePause = () => {
    if (paused) loadBoard();
    setPaused(!paused);
  };

  return { board, error, paused, togglePause, announcement, loadBoard };
}

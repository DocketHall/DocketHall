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

import { useCallback, useEffect, useRef, useState } from 'react';
import { formatApiError } from '../../../core/api.js';
import { publicRequest } from '../../../core/publicRequest.js';
import { describeChanges, snapshot } from './boardChanges.js';
import type { LiveBoard } from '../types.js';

/** The board as the public sees it, refreshed while the dialog is open. */
export default function useVotingBoard(agendaId: number | null, open: boolean) {
  const [board, setBoard] = useState<LiveBoard | null>(null);
  const [error, setError] = useState('');
  const [paused, setPaused] = useState(false);

  const requestRef = useRef(0);
  const [announcement, setAnnouncement] = useState('');
  const seenRef = useRef<ReturnType<typeof snapshot> | null>(null);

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
      // What a failed request or upload throws is an Error.
      setError((err as Error).message || 'Unable to load live voting board');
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

  return { board, error, paused, setPaused, announcement, loadBoard };
}

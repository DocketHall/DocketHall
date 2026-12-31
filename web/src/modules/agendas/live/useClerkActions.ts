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

import { useState } from 'react';
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import { api, formatDateOnly, todayIso } from '../../../core/api.js';
import { shortTime } from '../../../core/format.js';
import { holdFocus } from '../../../core/holdFocus.js';
import { useToast } from '../../../core/toast.jsx';
import { discardUnsavedChanges } from '../../../core/unsavedChanges.js';
import type { Agenda, AgendaItem, UpdateAgenda } from '../types.js';
import type { LiveBoardPatch } from './useBroadcast.js';
import { pluralOf } from '../../../core/words.js';
import type { AgendaDetailOut } from '../../../core/apiTypes/index.js';

interface ClerkOptions {
  agenda: Agenda;
  items: AgendaItem[];
  dirtyIds: string[];
  activeItemId: number | null;
  broadcasting: boolean;
  /** Whether the agenda is published: until it is, residents see nothing of the board. */
  finalized: boolean;
  syncLiveBoard: (patch: LiveBoardPatch) => Promise<boolean>;
  onAgendaUpdated?: UpdateAgenda;
  onSwitchTab?: (tab: string) => void;
}

/** Meeting times, the broadcast switch and the minutes draft, one at a time. */
export default function useClerkActions({
  agenda, items, dirtyIds, activeItemId, broadcasting, finalized, syncLiveBoard, onAgendaUpdated, onSwitchTab,
}: ClerkOptions) {
  const [working, setWorking] = useState(false);
  const showToast = useToast();

  const stampMeetingEvent = async (label: string) => {
    const early = label.endsWith('called to order') && agenda.meeting_date && agenda.meeting_date !== todayIso();
    if (early && !(await confirmAction({
      title: 'Call this meeting to order today?',
      message: `This meeting is set for ${formatDateOnly(agenda.meeting_date)}, not today.`,
      confirmLabel: 'Call to Order',
    }))) return;
    const stamp = shortTime(new Date());
    const line = `${label} at ${stamp}.`;
    const cur = (agenda.minutes_notes || '').trim();
    setWorking(true);
    try {
      const updated = await api<AgendaDetailOut>(`/api/agendas/${agenda.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ minutes_notes: cur ? `${cur}\n${line}` : line }),
        opened: { minutes_notes: cur },
      });
      onAgendaUpdated?.(updated);
      showToast(line, 'ok');
    } catch (err) {
      // What a failed request or upload throws is an Error.
      showToast((err as Error).message || 'Failed to record timestamp', 'error');
    } finally {
      setWorking(false);
    }
  };

  const toggleBroadcast = async () => {
    const next = !broadcasting;
    setWorking(true);
    if (await syncLiveBoard({ live_item_id: activeItemId, live_board_active: next })) {
      const on = finalized
        ? 'Live Voting Board is broadcasting'
        : 'Live Board is on, but residents see nothing until the agenda is finalized';
      showToast(next ? on : 'Live Voting Board paused', 'ok');
    }
    setWorking(false);
  };

  const compileDraft = async () => {
    const unsaved = items.filter((it) => dirtyIds.includes(String(it.id))).map((it) => it.position);
    if (unsaved.length && !(await confirmAction({
      title: 'Make the draft without the unsaved votes and notes?',
      message: `Not saved yet: ${pluralOf(unsaved.length, 'item')} ${unsaved.join(', ')}. They will not be in the draft, and they are lost when you leave this page.`,
      confirmLabel: 'Make Draft Without Them',
      danger: true,
    }))) return;
    const restore = holdFocus();
    setWorking(true);
    try {
      const updated = await api<AgendaDetailOut>(`/api/agendas/${agenda.id}/generate-minutes-draft`, { method: 'POST' });
      onAgendaUpdated?.(updated);
      showToast('Draft minutes are ready', 'ok');
      // The question above already covered the unsaved items.
      if (unsaved.length) discardUnsavedChanges(`/app/agendas/${agenda.id}/minutes`);
      onSwitchTab?.('minutes');
      restore();
    } catch (err) {
      showToast((err as Error).message || 'Could not generate the draft minutes', 'error');
    } finally {
      setWorking(false);
    }
  };

  return { working, stampMeetingEvent, toggleBroadcast, compileDraft };
}

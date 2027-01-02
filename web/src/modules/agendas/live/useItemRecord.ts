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

import { useEffect, useState } from 'react';
import { api } from '../../../core/api.js';
import { holdFocus } from '../../../core/holdFocus.js';
import { useRecordEdits } from '../../../core/recordForm.js';
import { useToast } from '../../../core/toast.jsx';
import { itemMinutes, trimmed } from '../rollCall.js';
import type { Dispatch, SetStateAction } from 'react';
import type { Agenda, AgendaItem, UpdateAgenda } from '../types.js';
import type { AgendaDetailOut } from '../../../core/apiTypes/index.js';

interface RecordOptions {
  agenda: Agenda;
  items: AgendaItem[];
  idx: number;
  setIdx: Dispatch<SetStateAction<number>>;
  onAgendaUpdated?: UpdateAgenda;
  calledToOrder: boolean;
  /** How many sit on the body, or 0 when the city has not listed them. */
  seats: number;
}

const VOTE_FIELDS = ['minutes_action', 'minutes_vote', 'minutes_motion_by', 'minutes_second_by', 'minutes_roll_call', 'minutes_vote_needed'];

/** Why a vote cannot be taken down now, or ''. Notes can always be saved. */
function voteRefusal(changed: object, tally: string, calledToOrder: boolean, seats: number) {
  if (!Object.keys(changed).some((name) => VOTE_FIELDS.includes(name))) return '';
  if (!calledToOrder) return 'Select Call to Order before recording a motion or vote. After a meeting, use Full Minutes & PDF.';
  const count = /^\s*(\d+)\s*[-–]\s*(\d+)/.exec(tally);
  const votes = count ? Number(count[1]) + Number(count[2]) : 0;
  return seats && votes > seats ? `The tally counts ${votes} votes, but this body has ${seats} members.` : '';
}

/** The vote and notes being typed for the current item, and saving them. */
export default function useItemRecord({ agenda, items, idx, setIdx, onAgendaUpdated, calledToOrder, seats }: RecordOptions) {
  const item = items[idx] || null;
  const saved = itemMinutes(item);
  const edits = useRecordEdits(item?.id ?? 'none', saved);
  const { changed, opened, dirtyIds, setValues, markSaved } = edits;
  // recordForm.js keeps edits by name, so their types are those of the saved record.
  const values = edits.values;
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<Error | null>(null);
  const showToast = useToast();

  const activeItemId = item?.id ?? null;
  useEffect(() => { setSaveError(null); }, [activeItemId]);

  const saveCurrentItem = async (advanceNext = false) => {
    if (!item) return;
    const next = () => { if (advanceNext && idx < items.length - 1) setIdx(idx + 1); };
    if (!Object.keys(changed).length) {
      if (!advanceNext) showToast('No changes to save', 'ok');
      next();
      return;
    }
    const refusal = voteRefusal(changed, values.minutes_vote || '', calledToOrder, seats);
    if (refusal) {
      setSaveError(new Error(refusal));
      return;
    }
    // "Save & Next Item" is removed on the last item.
    const restore = holdFocus();
    setSaveError(null);
    setSaving(true);
    try {
      const updated = await api<AgendaDetailOut>(`/api/agendas/${agenda.id}/items/${item.id}`, {
        method: 'PATCH',
        body: JSON.stringify(trimmed(changed)),
        opened,
      });
      onAgendaUpdated?.(updated);
      markSaved(changed);
      showToast(`Saved vote/action for Item ${item.position}`, 'ok');
      next();
      restore();
    } catch (err) {
      // What a failed request or upload throws is an Error.
      setSaveError(err as Error);
    } finally {
      setSaving(false);
    }
  };

  return { item, activeItemId, values, changed, dirtyIds, setValues, saving, saveError, saveCurrentItem };
}

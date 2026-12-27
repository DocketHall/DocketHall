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

import { useMemo, useState } from 'react';
import { todayIso } from '../../../core/api.js';
import { useUnsavedChanges } from '../../../core/unsavedChanges.js';
import { formValues, openedVisit } from './storage.js';
import type { SyncedQueue } from './useInspectionSync.js';
import type { OpenedVisit, QueuedInspection } from './storage.js';
import type { ChecklistEntry } from '../detailTypes.js';

export type ActiveInspection = ReturnType<typeof useActiveInspection>;

export function useActiveInspection(state: SyncedQueue) {
  const { search, me, queue, tab, selectedId, drafts, setChecklist, setResult, setNotes, setSignedBy, setSignatureData, setFormError, setSelectedId } = state;
  const { checklist, result, notes, signedBy, signatureData } = state;
  const today = todayIso();
  const filteredQueue = useMemo(() => {
    const ql = search.trim().toLowerCase();
    const myName = (me?.username || '').toLowerCase();
    return queue.filter((ins) => {
      if (tab === 'today') {
        if (ins.result !== 'scheduled') return false;
        if (ins.scheduled_date && ins.scheduled_date > today) return false;
      } else if (tab === 'mine') {
        if (ins.result !== 'scheduled') return false;
        if (myName && !(ins.inspector || '').toLowerCase().includes(myName)) return false;
      } else if (tab === 'scheduled') {
        if (ins.result !== 'scheduled') return false;
      } else if (tab === 'completed') {
        if (ins.result === 'scheduled' || ins.result === 'cancelled') return false;
      } else if (tab === 'cancelled') {
        if (ins.result !== 'cancelled') return false;
      }
      if (ql && !`${ins.permit_number} ${ins.property_address} ${ins.inspection_type} ${ins.inspector}`.toLowerCase().includes(ql)) {
        return false;
      }
      return true;
    });
  }, [queue, tab, search, today, me]);

  const activeIns = useMemo(() => queue.find((i) => i.id === selectedId) || null, [queue, selectedId]);

  // The form is filled when a different inspection appears, however it was reached:
  // a row, a map stop, its address after a reload, or Back.
  const [shownId, setShownId] = useState<number | null>(null);
  // What the form held when it was filled, or last kept as a draft on this device.
  const [keptForm, setKeptForm] = useState('');
  const [opened, setOpened] = useState<OpenedVisit | undefined>();
  if ((activeIns?.id ?? null) !== shownId) {
    setShownId(activeIns?.id ?? null);
    if (activeIns) {
      const form = formValues(activeIns, drafts[String(activeIns.id)], me);
      setChecklist(form.checklist);
      setResult(form.result);
      setNotes(form.notes);
      setSignedBy(form.signedBy);
      setSignatureData(form.signatureData);
      setFormError('');
      setKeptForm(JSON.stringify(form));
      setOpened(openedVisit(activeIns, drafts[String(activeIns.id)]));
    }
  }

  // The checklist buttons and the signature are not form fields, so the guard has to be told.
  const formNow = () => JSON.stringify({ checklist, result, notes, signedBy, signatureData });
  useUnsavedChanges(Boolean(activeIns) && formNow() !== keptForm, { discard: () => setShownId(null) });

  /** The form as it is now is kept on this device. */
  function noteDraftKept() {
    setKeptForm(formNow());
  }

  function openInspection(ins: QueuedInspection) {
    setSelectedId(ins.id);
  }

  function setChecklistStatus(idx: number, nextStatus: ChecklistEntry['status']) {
    setChecklist((prev) => prev.map((item, i) => (i === idx ? { ...item, status: nextStatus } : item)));
  }

  return { ...state, opened, today, filteredQueue, activeIns, shownId, setShownId, openInspection, setChecklistStatus, noteDraftKept };
}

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
import { announce } from '../../../core/announce.js';
import { api, formatDateOnly } from '../../../core/api.js';
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import { holdFocus } from '../../../core/holdFocus.js';
import { emptyReinspection } from './caseForms.js';
import type { FormEvent, MouseEvent } from 'react';
import type { useToast } from '../../../core/toast.jsx';
import type { UserPayload } from '../../../core/types.js';
import type { useCaseDrafts } from './useCaseDrafts.js';
import type { useCaseSelection } from './useCaseSelection.js';
import type { Complaint, Reinspection } from '../types.js';

/** Reinspections and messages on the open case. */
export function useCaseEntryActions({ me, selection, drafts, loadAll, showToast }: {
  me?: UserPayload | null;
  selection: ReturnType<typeof useCaseSelection>;
  drafts: ReturnType<typeof useCaseDrafts>;
  loadAll: () => unknown;
  showToast: ReturnType<typeof useToast>;
}) {
  const { selected, selectedIdRef, applyCase } = selection;
  const { reinspForm, setReinspForm, msgText, setMsgText, msgInternal, setMsgInternal, setError } = drafts;
  const [savingReinsp, setSavingReinsp] = useState(false);
  const [sendingMsg, setSendingMsg] = useState(false);

  async function handleLogReinspection(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (savingReinsp) return;
    setSavingReinsp(true);
    setError('reinsp', null);
    try {
      const updated = await api<Complaint>(`/api/complaints/${selected!.id}/reinspections`, {
        method: 'POST',
        body: JSON.stringify(reinspForm),
      });
      if (selectedIdRef.current === updated.id) {
        applyCase(updated);
        setReinspForm(emptyReinspection(me));
      }
      showToast('Reinspection recorded', 'ok');
      await loadAll();
    } catch (err) {
      setError('reinsp', err);
    } finally {
      setSavingReinsp(false);
    }
  }

  async function handleRemoveReinspection(e: MouseEvent<HTMLButtonElement>, ri: Reinspection) {
    const restore = holdFocus(e.currentTarget);
    if (!(await confirmAction({ message: `Remove the reinspection on ${formatDateOnly(ri.inspect_date, 'TBD')}?`, confirmLabel: 'Remove', danger: true }))) return;
    const updated = await api<Complaint>(`/api/complaints/${selected!.id}/reinspections/${ri.id}`, { method: 'DELETE' });
    applyCase(updated);
    await loadAll();
    announce('Reinspection removed');
    restore();
  }

  async function handleSendMessage(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!msgText.trim()) return;
    setSendingMsg(true);
    setError('msg', null);
    try {
      const updated = await api<Complaint>(`/api/complaints/${selected!.id}/messages`, {
        method: 'POST',
        body: JSON.stringify({ body: msgText.trim(), is_internal: msgInternal }),
      });
      if (selectedIdRef.current === updated.id) {
        applyCase(updated);
        setMsgText('');
        setMsgInternal(false);
      }
      showToast(
        msgInternal ? 'Internal note added'
          : updated.complainant_emailed === false ? 'Message saved, but nobody was emailed: there is no email address, or email is not set up'
            : 'Message sent',
        'ok',
      );
      await loadAll();
    } catch (err) {
      setError('msg', err);
    } finally {
      setSendingMsg(false);
    }
  }

  return { savingReinsp, sendingMsg, handleLogReinspection, handleRemoveReinspection, handleSendMessage };
}

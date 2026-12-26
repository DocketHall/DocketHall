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

import { useRef, useState } from 'react';
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import { api } from '../../../core/api.js';
import { changedFields } from '../../../core/formFields.js';
import { holdFocus } from '../../../core/holdFocus.js';
import { mailIsSetUp } from '../../../core/mailStatus.js';
import { useToast } from '../../../core/toast.jsx';
import { EMPTY_FORM, toForm, toPayload } from './programForm.js';
import type { FormEvent } from 'react';
import type { Program } from '../types.js';

/** The create and edit form, and deleting a program. */
export default function useProgramEditor({ rosterProg, setRosterProg, loadRoster, loadPrograms }: {
  rosterProg: Program | null;
  setRosterProg: (program: Program | null) => void;
  loadRoster: (programId: number) => void;
  loadPrograms: () => Promise<void>;
}) {
  const showToast = useToast();
  const [editingId, setEditingId] = useState<number | null>(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [saving, setSaving] = useState(false);
  const [saveErr, setSaveErr] = useState<unknown>(null);
  // The program as it was opened, so that saving sends only what was changed.
  const openedRef = useRef<Program | null>(null);

  function closeEditor() {
    openedRef.current = null;
    setEditingId(null);
    setForm(EMPTY_FORM);
    setSaveErr(null);
  }

  /** Cancelling emails those registered, so say who is told and who is not before it is saved. */
  async function agreedToCancel(program: Program) {
    const registered = program.enrolled_count + program.waitlist_count;
    if (!registered) return true;
    const mail = await mailIsSetUp();
    const told = mail
      ? 'Everyone with an email address is emailed that it is cancelled. Tell the others yourself.'
      : 'Outgoing email is not set up or could not be checked, so tell them yourself.';
    return confirmAction({
      title: `Cancel the program "${program.title}"?`,
      message: `${registered} ${registered === 1 ? 'registration is' : 'registrations are'} on its roster. ${told} Paid fees are not refunded.`,
      confirmLabel: 'Cancel Program',
      cancelLabel: 'Go Back',
    });
  }

  async function saveProgram(e: FormEvent) {
    e.preventDefault();
    if (saving) return;
    if (!form.no_limit && !(Number(form.capacity) >= 1)) {
      setSaveErr({ message: 'Enter a capacity of at least 1, or choose "No limit"', detail: [{ loc: ['body', 'capacity'], msg: 'Required' }] });
      return;
    }
    setSaving(true);
    setSaveErr(null);
    try {
      const payload = toPayload(form);
      if (editingId) {
        const changes = changedFields(payload, toPayload(toForm(openedRef.current!)));
        if (changes.status === 'cancelled' && !(await agreedToCancel(openedRef.current!))) return;
        const res = Object.keys(changes).length
          ? await api(`/api/calendar/programs/${editingId}`, { method: 'PATCH', body: JSON.stringify(changes) })
          : null;
        const promoted = res?.promoted_registration_numbers || [];
        showToast(
          promoted.length ? `Program updated. Confirmed from the waitlist: ${promoted.join(', ')}` : 'Program updated',
          'ok',
        );
        if (promoted.length && rosterProg?.id === editingId) loadRoster(editingId);
      } else {
        await api('/api/calendar/programs', { method: 'POST', body: JSON.stringify(payload) });
        showToast('Program created', 'ok');
      }
      closeEditor();
      await loadPrograms();
    } catch (err) {
      setSaveErr(err);
    } finally {
      setSaving(false);
    }
  }

  function startEdit(p: Program) {
    openedRef.current = p;
    setEditingId(p.id);
    setForm(toForm(p));
  }

  async function deleteProgram(p: Program) {
    const restore = holdFocus();
    if (!(await confirmAction(`Delete program "${p.title}" and all its registrations?`))) return;
    try {
      await api(`/api/calendar/programs/${p.id}`, { method: 'DELETE' });
      showToast('Program deleted', 'ok');
      if (rosterProg?.id === p.id) setRosterProg(null);
      if (editingId === p.id) closeEditor();
      await loadPrograms();
      restore();
    } catch (err) {
      showToast((err as Error).message, 'error');
    }
  }

  return { editingId, form, setForm, saving, saveErr, closeEditor, saveProgram, startEdit, deleteProgram };
}

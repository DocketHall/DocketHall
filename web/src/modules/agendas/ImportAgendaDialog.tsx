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

import React, { useMemo, useState } from 'react';
import { api, formatDateOnly } from '../../core/api.js';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import ModalDialog from '../../core/ModalDialog.jsx';
import CloseDialogButton from '../../core/CloseDialogButton.jsx';
import ModalHeader from '../../core/ModalHeader.jsx';
import { useToast } from '../../core/toast.jsx';
import FormError from '../../core/FormError.jsx';
import LoadError from '../../core/LoadError.jsx';
import { holdFocus } from '../../core/holdFocus.js';
import { listOf, refresh } from '../../core/loaded.js';
import { useApi, useRows } from '../../core/useApi.js';
import ImportableSections from './import/ImportableSections.jsx';
import type { AgendaDetailOut, AgendaOut } from '../../core/apiTypes/index.js';

interface ImportAgendaDialogProps {
  currentAgendaId: number;
  onClose: () => void;
}

export default function ImportAgendaDialog({ currentAgendaId, onClose }: ImportAgendaDialogProps) {
  const list = useRows<AgendaOut>('/api/agendas', { fallback: 'Agendas could not be loaded.' });
  const others = useMemo(() => listOf(list.data).filter((a) => a.id !== currentAgendaId), [list.data, currentAgendaId]);
  const [chosenId, setChosenId] = useState('');
  const sourceId = others.some((a) => String(a.id) === chosenId) ? chosenId : String(others[0]?.id ?? '');
  const { data: source, loading, error: err, reload } = useApi<AgendaDetailOut>(sourceId ? `/api/agendas/${sourceId}` : null);
  const [moveErr, setMoveErr] = useState<Error | null>(null);
  const [busy, setBusy] = useState(false);
  const showToast = useToast();

  const importHere = async (path: string, body: { section?: string; copy: boolean }, label: string) => {
    if (busy) return;
    const restore = holdFocus();
    setBusy(true);
    setMoveErr(null);
    try {
      // The buttons that call this are drawn from `source`.
      await api(`/api/agendas/${source!.id}/${path}`, {
        method: 'POST',
        body: JSON.stringify({ ...body, target_agenda_id: currentAgendaId }),
      });
      showToast(`${body.copy ? 'Copied' : 'Moved'} ${label} here`, 'ok');
      await refresh('/api/agendas');
      restore();
    } catch (error) {
      setMoveErr(error as Error);
    } finally {
      setBusy(false);
    }
  };

  return (
    <ModalDialog className="modal-backdrop" ariaLabelledBy="import-agenda-dialog-title" onClose={onClose}>
      <div className="modal-card md">
      <ModalHeader id="import-agenda-dialog-title">Import Items from Another Agenda</ModalHeader>
      <p className="muted flush-top">
        Move or copy individual items or whole sections from another agenda into this one.
      </p>
      <div className="field">
        <label htmlFor="import-source-agenda">Source Agenda</label>
        <select
          id="import-source-agenda"
          data-no-unsaved // chooses what the list shows
          aria-disabled={busy || undefined}
          value={sourceId}
          onChange={(e) => { if (!busy) { setChosenId(e.target.value); setMoveErr(null); } }}
        >
          {!others.length ? (
            <option value="">(No other agendas available)</option>
          ) : others.map(a => (
            <option key={a.id} value={a.id}>{a.meeting_date ? `${a.title} (${formatDateOnly(a.meeting_date)})` : a.title}</option>
          ))}
        </select>
      </div>

      <div className="stack scroll-y gap-below">
        {list.error && <LoadError message={list.error} onRetry={list.reload} />}
        {list.data && !others.length && <p className="muted">Create another agenda first to import items from it.</p>}
        {(list.loading || loading) && <LoadingSkeleton variant="table" label="Loading…" />}
        {err && <LoadError what="This agenda" message={err} onRetry={reload} />}
        {source && !(source.items || []).length && <p className="muted">This agenda has no items.</p>}
        <ImportableSections items={source?.items} busy={busy} importHere={importHere} />
      </div>

      <FormError error={moveErr} />
      <div className="modal-footer">
        <CloseDialogButton>Close</CloseDialogButton>
      </div>
      </div>
    </ModalDialog>
  );
}

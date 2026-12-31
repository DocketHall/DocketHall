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

import React, { useCallback, useEffect, useState } from 'react';
import { api, formatDateOnly } from '../../core/api.js';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import ModalDialog from '../../core/ModalDialog.jsx';
import CloseDialogButton from '../../core/CloseDialogButton.jsx';
import ModalHeader from '../../core/ModalHeader.jsx';
import { useToast } from '../../core/toast.jsx';
import FormError from '../../core/FormError.jsx';
import LoadError from '../../core/LoadError.jsx';
import { holdFocus } from '../../core/holdFocus.js';
import { fetchAllPages } from '../../core/fetchAllPages.js';
import ImportableSections from './import/ImportableSections.jsx';
import type { Agenda, AgendaSummary } from './types.js';
import type { AgendaDetailOut, AgendaOut } from '../../core/apiTypes/index.js';

interface ImportAgendaDialogProps {
  currentAgendaId: number;
  onClose: () => void;
  onImported?: () => Promise<void>;
}

export default function ImportAgendaDialog({ currentAgendaId, onClose, onImported }: ImportAgendaDialogProps) {
  const [others, setOthers] = useState<AgendaSummary[]>([]);
  const [sourceId, setSourceId] = useState('');
  const [srcData, setSrcData] = useState<Agenda | null>(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState('');
  const [moveErr, setMoveErr] = useState<Error | null>(null);
  const [listErr, setListErr] = useState('');
  const [busy, setBusy] = useState(false);
  const [reloads, setReloads] = useState(0);
  const showToast = useToast();

  const loadList = useCallback(async () => {
    setListErr('');
    try {
      const all = await fetchAllPages<AgendaOut>('/api/agendas', { firstPageBare: true });
      const list = (Array.isArray(all) ? all : []).filter((a: AgendaSummary) => a.id !== currentAgendaId);
      setOthers(list);
      setSourceId(list.length ? String(list[0].id) : '');
      setReloads(n => n + 1);
    } catch (error) {
      // What a failed request or upload throws is an Error.
      setListErr((error as Error).message || 'Agendas could not be loaded.');
    }
  }, [currentAgendaId]);

  useEffect(() => {
    void loadList();
  }, [loadList]);

  useEffect(() => {
    if (!sourceId) return undefined;
    let stale = false;
    setSrcData(null);
    setErr('');
    setMoveErr(null);
    setLoading(true);
    api<AgendaDetailOut>(`/api/agendas/${sourceId}`)
      .then((data) => { if (!stale) setSrcData(data); })
      .catch((error) => { if (!stale) setErr(error.message); })
      .finally(() => { if (!stale) setLoading(false); });
    return () => { stale = true; };
  }, [sourceId, reloads]);

  // Never offer items of an agenda other than the one selected.
  const source = !loading && srcData && String(srcData.id) === sourceId ? srcData : null;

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
      await onImported?.();
      setReloads(n => n + 1);
      // The moved row disappears once the source list has reloaded.
      setTimeout(restore, 300);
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
          onChange={(e) => { if (!busy) setSourceId(e.target.value); }}
        >
          {!others.length ? (
            <option value="">(No other agendas available)</option>
          ) : others.map(a => (
            <option key={a.id} value={a.id}>{a.meeting_date ? `${a.title} (${formatDateOnly(a.meeting_date)})` : a.title}</option>
          ))}
        </select>
      </div>

      <div className="stack scroll-y gap-below">
        {listErr && <LoadError message={listErr} onRetry={loadList} />}
        {!listErr && !others.length && <p className="muted">Create another agenda first to import items from it.</p>}
        {loading && <LoadingSkeleton variant="table" label="Loading…" />}
        {err && <LoadError what="This agenda" message={err} onRetry={() => setReloads((n) => n + 1)} />}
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

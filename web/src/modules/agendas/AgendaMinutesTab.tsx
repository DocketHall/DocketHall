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
import { api } from '../../core/api.js';
import LoadError from '../../core/LoadError.jsx';
import { trimmed } from './rollCall.js';
import { useRecordEdits } from '../../core/recordForm.js';
import AttendanceCard from './minutes/AttendanceCard.jsx';
import ItemMinutesCard from './minutes/ItemMinutesCard.jsx';
import OrdinanceHistory from './minutes/OrdinanceHistory.jsx';
import SendForApprovalDialog from './minutes/SendForApprovalDialog.jsx';
import useAutosave from './minutes/useAutosave.js';
import useMinutesPdf from './minutes/useMinutesPdf.js';
import useOrdinanceHistory from './minutes/useOrdinanceHistory.js';
import useSendForApproval from './minutes/useSendForApproval.js';
import type { FormEvent } from 'react';
import type { Agenda, FormMessage, UpdateAgenda } from './types.js';
import { useSpokenMessage } from '../../core/useSpokenMessage.js';
import type { AgendaDetailOut, CouncilRosterOut } from '../../core/apiTypes/index.js';

interface AgendaMinutesTabProps {
  agenda: Agenda;
  onAgendaUpdated?: UpdateAgenda;
  onReload?: () => Promise<void>;
  onNavigate?: (hash: string) => void;
}

export default function AgendaMinutesTab({ agenda, onAgendaUpdated, onReload, onNavigate }: AgendaMinutesTabProps) {
  const saved = {
    minutes_attendance: agenda.minutes_attendance || '',
    minutes_notes: agenda.minutes_notes || '',
    minutes_status: agenda.minutes_status || 'draft',
  };
  const edits = useRecordEdits(agenda.id, saved);
  const { values, changed, opened, setValues, markSaved } = edits;
  const [savingMeta, setSavingMeta] = useState(false);
  const [rosterMembers, setRosterMembers] = useState<string[]>([]);
  const [rosterErr, setRosterErr] = useState('');
  const [generating, setGenerating] = useState(false);
  const [msg, setMsg] = useState<FormMessage>({ text: '', isError: false });
  useSpokenMessage(msg);
  const history = useOrdinanceHistory();
  const approval = useSendForApproval({ agenda, setMsg });
  const pdf = useMinutesPdf({ agenda, onAgendaUpdated, onReload, setMsg });

  const loadRoster = useCallback(() => {
    setRosterErr('');
    api<CouncilRosterOut>(`/api/agendas/council-members?body=${encodeURIComponent(agenda.body || '')}`)
      .then((d) => setRosterMembers(d.members || []))
      .catch((err) => setRosterErr(err.message || 'The council roster could not be loaded.'));
  }, [agenda.body]);
  useEffect(() => { loadRoster(); }, [loadRoster]);

  async function saveMeta(fields: Partial<typeof saved>) {
    const updated = await api<AgendaDetailOut>(`/api/agendas/${agenda.id}`, {
      method: 'PATCH',
      body: JSON.stringify(trimmed(fields)),
      opened,
    });
    onAgendaUpdated?.(updated);
    markSaved(fields);
  }

  async function handleGenerateDraft() {
    setGenerating(true);
    setMsg({ text: '', isError: false });
    try {
      // The draft is added to the saved notes, so save what was typed first.
      const { minutes_status: _status, ...typed } = changed;
      if (Object.keys(typed).length) await saveMeta(typed);
      onAgendaUpdated?.(await api<AgendaDetailOut>(`/api/agendas/${agenda.id}/generate-minutes-draft`, { method: 'POST' }));
      setMsg({ text: 'Draft minutes are ready. The minutes PDF prints each item’s motion and vote.', isError: false });
    } catch (err) {
      // What a failed request or upload throws is an Error.
      setMsg({ text: (err as Error).message, isError: true, error: err });
    } finally {
      setGenerating(false);
    }
  }

  /** Whether it was saved. */
  async function trySave(fields: Partial<typeof saved>, done: string, byItself = false) {
    setMsg({ text: '', isError: false });
    setSavingMeta(true);
    try {
      await saveMeta(fields);
      setMsg({ text: done, isError: false });
      return true;
    } catch (err) {
      // What a failed request or upload throws is an Error.
      setMsg({ text: (err as Error).message, isError: true, error: err, byItself });
      return false;
    } finally {
      setSavingMeta(false);
    }
  }

  const handleMetaSave = async (e: FormEvent) => {
    e.preventDefault();
    if (savingMeta) return;
    if (!Object.keys(changed).length) {
      setMsg({ text: 'No changes to save.', isError: false });
      return;
    }
    await trySave(changed, 'Saved.');
  };
  // What is approved changes only when somebody presses a button.
  const autosave = useAutosave(changed, agenda.minutes_status !== 'approved', () => trySave(changed, 'Saved.', true));
  const setStatus = (status: typeof saved.minutes_status) => trySave({ ...changed, minutes_status: status }, status === 'approved' ? 'The minutes are approved.' : 'The minutes are a draft again.');

  const items = agenda.items || [];
  let lastSec: string | null = null;

  return (
    <div id="agenda-minutes-pane">
      <datalist id="minutes-action-datalist">
        <option value="Approved" />
        <option value="Approved as Amended" />
        <option value="Denied" />
        <option value="Tabled" />
        <option value="Referred" />
        <option value="No Action" />
        <option value="Informational" />
      </datalist>

      <AttendanceCard
        agenda={agenda}
        values={values}
        setValues={setValues}
        msg={msg}
        savingMeta={savingMeta}
        generating={generating}
        handleMetaSave={handleMetaSave}
        onBlur={autosave.onBlur}
        setStatus={setStatus}
        members={rosterMembers}
        handleGenerateDraft={handleGenerateDraft}
        approval={approval}
        history={history}
        pdf={pdf}
        onNavigate={onNavigate}
      />

      {approval.sendModalOpen && <SendForApprovalDialog approval={approval} />}

      {history.showOrdinances && (
        <OrdinanceHistory
          ordinancesErr={history.ordinancesErr}
          ordinances={history.ordinances}
          loadOrdinances={history.loadOrdinances}
        />
      )}

      {rosterErr && <LoadError message={`Council roster: ${rosterErr}`} onRetry={loadRoster} />}
      {!items.length ? (
        <div className="card muted">No agenda items yet.</div>
      ) : items.map(item => {
        const sec = (item.section || '').trim();
        const showSec = sec && sec !== lastSec;
        lastSec = sec;
        return (
          <React.Fragment key={item.id}>
            {showSec && (
              <div className="kicker text-link gap-between">
                <h2 className="plain-heading">{sec}</h2>
              </div>
            )}
            <ItemMinutesCard agendaId={agenda.id} item={item} rosterMembers={rosterMembers} attendance={values.minutes_attendance} locked={agenda.minutes_status === 'approved'} onSaved={onAgendaUpdated} />
          </React.Fragment>
        );
      })}
    </div>
  );
}

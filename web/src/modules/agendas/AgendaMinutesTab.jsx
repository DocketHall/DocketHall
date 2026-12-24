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
import { announce } from '../../core/announce.js';
import AttendanceCard from './minutes/AttendanceCard.jsx';
import ItemMinutesCard from './minutes/ItemMinutesCard.jsx';
import OrdinanceHistory from './minutes/OrdinanceHistory.jsx';
import SendForApprovalDialog from './minutes/SendForApprovalDialog.jsx';
import useMinutesPdf from './minutes/useMinutesPdf.js';
import useOrdinanceHistory from './minutes/useOrdinanceHistory.js';
import useSendForApproval from './minutes/useSendForApproval.js';

export default function AgendaMinutesTab({ me = null, agenda, onAgendaUpdated, onReload, onNavigate }) {
  const saved = {
    minutes_attendance: agenda.minutes_attendance || '',
    minutes_notes: agenda.minutes_notes || '',
    minutes_status: agenda.minutes_status || 'draft',
  };
  const edits = useRecordEdits(agenda.id, saved);
  const { changed, setValues, markSaved } = edits;
  const values = /** @type {typeof saved} */ (edits.values);
  const [savingMeta, setSavingMeta] = useState(false);
  const [rosterMembers, setRosterMembers] = useState([]);
  const [rosterErr, setRosterErr] = useState('');
  const [generating, setGenerating] = useState(false);
  const [msg, setMsg] = useState(/** @type {import('./types.js').FormMessage} */ ({ text: '', isError: false }));
  const history = useOrdinanceHistory();
  const approval = useSendForApproval({ agenda, setMsg });
  const pdf = useMinutesPdf({ me, agenda, onAgendaUpdated, onReload, setMsg });

  const loadRoster = useCallback(() => {
    setRosterErr('');
    api('/api/agendas/council-members')
      .then((d) => setRosterMembers(d.members || []))
      .catch((err) => setRosterErr(err.message || 'The council roster could not be loaded.'));
  }, []);
  useEffect(() => { loadRoster(); }, [loadRoster]);

  async function saveMeta(fields) {
    const updated = await api(`/api/agendas/${agenda.id}`, {
      method: 'PATCH',
      body: JSON.stringify(trimmed(fields)),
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
      onAgendaUpdated?.(await api(`/api/agendas/${agenda.id}/generate-minutes-draft`, { method: 'POST' }));
      setMsg({ text: 'Auto-generated draft minutes from motions and roll-call votes.', isError: false });
      announce('Draft minutes generated');
    } catch (err) {
      setMsg({ text: err.message, isError: true, error: err });
    } finally {
      setGenerating(false);
    }
  }

  const handleMetaSave = async (e) => {
    e.preventDefault();
    if (!Object.keys(changed).length) {
      setMsg({ text: 'No changes to save.', isError: false });
      return;
    }
    setMsg({ text: '', isError: false });
    setSavingMeta(true);
    try {
      await saveMeta(changed);
      setMsg({ text: 'Saved.', isError: false });
      announce('Attendance and notes saved');
    } catch (err) {
      setMsg({ text: err.message, isError: true, error: err });
    } finally {
      setSavingMeta(false);
    }
  };

  const items = agenda.items || [];
  let lastSec = null;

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
        handleGenerateDraft={handleGenerateDraft}
        approval={approval}
        history={history}
        pdf={pdf}
        onNavigate={onNavigate}
      />

      {pdf.overrideDialog}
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
              <div style={{ fontSize: '.82rem', fontWeight: 700, letterSpacing: '.04em', textTransform: 'uppercase', color: 'var(--cd-blue-900)', margin: '1rem 0 .4rem', paddingLeft: '.25rem', borderLeft: '3px solid var(--cd-blue-700)' }}>
                {sec}
              </div>
            )}
            <ItemMinutesCard agendaId={agenda.id} item={item} rosterMembers={rosterMembers} onSaved={onAgendaUpdated} />
          </React.Fragment>
        );
      })}
    </div>
  );
}

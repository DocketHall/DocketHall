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

import React, { useState } from 'react';
import type { ChangeEvent } from 'react';
import BusyButton from '../../../core/BusyButton.jsx';
import Field from '../../../core/Field.jsx';
import { FileButton } from '../../../core/FileInput.jsx';
import LiveStatus from '../../../core/LiveStatus.jsx';
import LoadError from '../../../core/LoadError.jsx';
import PageHeader from '../../../core/PageHeader.jsx';
import { useToast } from '../../../core/toast.jsx';
import { useUnsavedChanges } from '../../../core/unsavedChanges.js';
import { useApi } from '../../../core/useApi.js';
import { counted } from '../../../core/words.js';
import type { AgendaPreferencesOut } from '../../../core/apiTypes/index.js';
import PastFilesTable, { KINDS } from './PastFilesTable.jsx';
import { canLookInside, isReady, isWaiting, usePastFiles } from './usePastFiles.js';

// Lets a button pick a whole folder; React's types do not list `directory`
const FOLDER_PICKER = { webkitdirectory: '', directory: '' };

/** Bring in the agendas, packets and minutes of meetings from before the city used DocketHall. */
export default function ImportPastMeetingsPage({ onNavigate }: { onNavigate: (hash: string) => void }) {
  const showToast = useToast();
  const prefs = useApi<AgendaPreferencesOut>('/api/agendas/preferences', { fallback: 'The boards could not be loaded.' });
  const { files, progress, looking, add, change, readExport, lookInside, fillEmpty, importReady, remove } = usePastFiles();
  const [reading, setReading] = useState(false);
  const [readError, setReadError] = useState('');
  const [reason, setReason] = useState('');
  const waiting = files.filter(isWaiting);
  const ready = files.filter(isReady);
  const unclear = files.filter(canLookInside);
  const busy = reading || Boolean(progress) || Boolean(looking);
  const bodies = prefs.data?.bodies || [];
  useUnsavedChanges(waiting.length > 0);

  const pick = async (e: ChangeEvent<HTMLInputElement>, read: (picked: File[]) => Promise<void>) => {
    const picked = Array.from(e.target.files || []);
    e.target.value = ''; // so that choosing the same files again still counts as a change
    setReading(true);
    setReadError('');
    try {
      await read(picked);
    } catch (err) {
      setReadError((err as Error).message); // what a failed request throws is an Error
    } finally {
      setReading(false);
    }
  };

  const learnPages = async ([xml]: File[]) => {
    if (xml) showToast(`The export says on which page ${counted(await readExport(xml), 'file')} stood`);
  };

  const send = async () => {
    const { sent, failed } = await importReady(reason.trim());
    showToast(`${counted(sent, 'file')} imported${failed ? `, ${failed} not imported. The list says why.` : ''}`, failed ? 'error' : 'ok');
  };

  return (
    <section>
      <PageHeader
        title="Import Past Meetings"
        subtitle="Add the agendas, packets and minutes of earlier meetings. They arrive as drafts, and nobody is emailed."
        actions={(
          <>
            <button type="button" className="btn sm" onClick={() => onNavigate('#agendas/past-meetings/publish')}>Publish Past Meetings</button>
            <button type="button" className="btn sm" onClick={() => onNavigate('#agendas')}>Back to Agendas</button>
          </>
        )}
      />
      {prefs.error && <div className="card"><LoadError message={prefs.error} onRetry={prefs.reload} /></div>}
      {prefs.data && (
        <div className="card">
          <p className="flush-top">
            The date, the board and the kind of each file are read from its name, and the board and the kind also from its folder. Check them before you import. Parts of one packet and Word files are attachments.
            For the files of an old WordPress site, its export says on which page each file stood, such as 2012 Minutes.
          </p>
          <div className="actions gap-below">
            <FileButton kind="agenda_archive" multiple busy={busy} onChange={(e) => pick(e, add)}>Choose Files</FileButton>
            <FileButton kind="agenda_archive" quiet multiple busy={busy} {...FOLDER_PICKER} onChange={(e) => pick(e, add)}>Choose a Folder</FileButton>
            <FileButton kind="site_export" quiet busy={busy} onChange={(e) => pick(e, learnPages)}>Choose a WordPress Export</FileButton>
          </div>
          {readError && <p role="alert" className="error-msg">{readError}</p>}
          {files.length > 0 && (
            <>
              {(unclear.length > 0 || looking) && (
                <div className="actions gap-below">
                  <BusyButton type="button" className="btn" busy={Boolean(looking)} disabled={busy} onClick={lookInside}>
                    Look Inside {counted(unclear.length, 'File')}
                  </BusyButton>
                  <span className="muted">Fills empty boxes from the first page of the PDF.</span>
                </div>
              )}
              <div className="row gap-below">
                <Field label="Board for files that do not say">
                  <select id="past-fill-body" value="" disabled={busy} onChange={(e) => fillEmpty('body', e.target.value)}>
                    <option value="">Choose…</option>
                    {bodies.map((b) => <option key={b} value={b}>{b}</option>)}
                  </select>
                </Field>
                <Field label="Kind for files that do not say">
                  <select id="past-fill-kind" value="" disabled={busy} onChange={(e) => fillEmpty('file_kind', e.target.value)}>
                    <option value="">Choose…</option>
                    {KINDS.map(([kind, label]) => <option key={kind} value={kind}>{label}</option>)}
                  </select>
                </Field>
                <Field
                  label="Reason for taking files that fail the accessibility checks"
                  className="full-basis"
                  hint="Only for an administrator, and only where the city refuses such files. At least 8 characters. Kept in the audit log."
                >
                  <input id="past-reason" maxLength={500} value={reason} disabled={busy} onChange={(e) => setReason(e.target.value)} />
                </Field>
              </div>
              <PastFilesTable files={files} bodies={bodies} busy={busy} onChange={change} onRemove={remove} onNavigate={onNavigate} />
              <LiveStatus className="muted">
                {looking && `Looking inside ${looking.done + 1} of ${counted(looking.of, 'file')}. Keep this page open.`}
                {!looking && (progress
                  ? `Importing ${Math.min(progress.done + 1, progress.of)} of ${counted(progress.of, 'file')}. Keep this page open.`
                  : `${ready.length} of ${counted(waiting.length, 'waiting file')} ready to import.`)}
              </LiveStatus>
              <div className="actions">
                <BusyButton type="button" className="btn primary" busy={busy} disabled={!ready.length} onClick={send}>
                  Import {counted(ready.length, 'File')}
                </BusyButton>
              </div>
            </>
          )}
        </div>
      )}
    </section>
  );
}

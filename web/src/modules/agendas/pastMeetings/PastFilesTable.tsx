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

import React from 'react';
import DataTable from '../../../core/DataTable.jsx';
import { isWaiting } from './usePastFiles.js';
import type { PastFile, PastFileChoice } from './usePastFiles.js';

export const KINDS = [['packet', 'Agenda or packet'], ['minutes', 'Minutes'], ['attachment', 'Attachment']] as const;

interface PastFilesTableProps {
  files: PastFile[];
  bodies: string[];
  busy: boolean;
  onChange: (id: number, changes: Partial<PastFileChoice>) => void;
  onRemove: (id: number) => void;
  onNavigate: (hash: string) => void;
}

function Result({ file, onNavigate }: { file: PastFile; onNavigate: (hash: string) => void }) {
  const { imported, problem, refused, notes } = file;
  return (
    <>
      {imported && (
        <div>
          {imported.added ? 'Added to ' : 'Was already on '}
          <button type="button" className="link-btn" onClick={() => onNavigate(`#agendas/${imported.agenda_id}`)}>{imported.agenda_title}</button>
        </div>
      )}
      {(problem || refused) && <div className="error-msg">{problem || refused}</div>}
      {notes.map((note) => <div key={note} className="box-warn box-pad-sm small-text">{note}</div>)}
      {isWaiting(file) && !refused && !(file.meeting_date && file.body && file.file_kind) && <span className="muted">Fill in the empty boxes</span>}
    </>
  );
}

function FileRow({ file, bodies, busy, onChange, onRemove, onNavigate }: Omit<PastFilesTableProps, 'files'> & { file: PastFile }) {
  const { name } = file.file;
  const fixed = busy || !isWaiting(file);
  const set = (changes: Partial<PastFileChoice>) => onChange(file.id, changes);
  return (
    <tr>
      <td>{name}</td>
      <td>
        <input type="date" aria-label={`Meeting date of ${name}`} value={file.meeting_date} disabled={fixed} onChange={(e) => set({ meeting_date: e.target.value })} />
      </td>
      <td>
        <select aria-label={`Board of ${name}`} value={file.body} disabled={fixed} onChange={(e) => set({ body: e.target.value })}>
          <option value="">Choose…</option>
          {bodies.map((b) => <option key={b} value={b}>{b}</option>)}
        </select>
      </td>
      <td>
        <select aria-label={`Meeting type of ${name}`} value={file.special ? 'special' : 'regular'} disabled={fixed} onChange={(e) => set({ special: e.target.value === 'special' })}>
          <option value="regular">Regular</option>
          <option value="special">Special</option>
        </select>
      </td>
      <td>
        <select
          aria-label={`What ${name} is`}
          value={file.file_kind}
          disabled={fixed}
          onChange={(e) => set({ file_kind: KINDS.find(([kind]) => kind === e.target.value)?.[0] ?? '' })}
        >
          <option value="">Choose…</option>
          {KINDS.map(([kind, label]) => <option key={kind} value={kind}>{label}</option>)}
        </select>
      </td>
      <td><Result file={file} onNavigate={onNavigate} /></td>
      <td>
        {!file.imported && (
          <button type="button" className="btn sm" disabled={busy} aria-label={`Leave out ${name}`} onClick={() => onRemove(file.id)}>Leave Out</button>
        )}
      </td>
    </tr>
  );
}

/** One line for each file, to correct what its name suggested. */
export default function PastFilesTable({ files, ...rest }: PastFilesTableProps) {
  return (
    <div className="scroll-x" role="region" aria-label="Files to import" tabIndex={0}>
      <DataTable aria-label="Files to import">
        <thead>
          <tr><th>File</th><th>Meeting Date</th><th>Board</th><th>Meeting</th><th>This File Is</th><th>Result</th><th>Actions</th></tr>
        </thead>
        <tbody>
          {files.map((file) => <FileRow key={file.id} file={file} {...rest} />)}
        </tbody>
      </DataTable>
    </div>
  );
}

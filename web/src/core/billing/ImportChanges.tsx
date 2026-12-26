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
import type { ImportChangesWaiting } from '../componentTypes.js';
import BusyButton from '../BusyButton.jsx';

/** What a file would change on bills that are already there. Nothing is saved until staff agree. */
export default function ImportChanges({ waiting, importing, onConfirm, onCancel }: {
  waiting: ImportChangesWaiting | null; importing: boolean; onConfirm: () => void; onCancel: () => void;
}) {
  if (!waiting) return null;
  const count = waiting.changes.length;
  return (
    <div role="alert" className="stack">
      <p className="flush">
        <strong>This file changes {count} bill{count === 1 ? '' : 's'} that you already have.</strong> Nothing has been imported yet.
      </p>
      <ul className="note-list scroll-y">
        {waiting.changes.map((bill) => (
          <li key={bill.row}>
            Row {bill.row}, {bill.reference_number}:{' '}
            {bill.changes.map((c) => `${c.field}: ${c.before || 'blank'} → ${c.after || 'blank'}`).join('; ')}
          </li>
        ))}
      </ul>
      <div className="actions">
        <BusyButton type="button" className="btn sm danger" busy={importing} onClick={onConfirm}>
          {importing ? 'Importing…' : 'Import and Change These Bills'}
        </BusyButton>
        <button type="button" className="btn sm" disabled={importing} onClick={onCancel}>Do Not Import</button>
      </div>
    </div>
  );
}

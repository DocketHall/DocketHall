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
import BusyButton from '../../../core/BusyButton.jsx';

/** Actions on the ticked sections. */
export default function BulkActionBar({ selection, allChapters, onAction }) {
  const { selectedIds, setSelectedIds, bulkMoveChapId, setBulkMoveChapId, bulkActionBusy } = selection;
  if (!selectedIds.size) return null;
  return (
    <div className="code-lib-bulk-bar" role="region" aria-label="Bulk City Code actions">
      <strong>{selectedIds.size} selected</strong>
      <div className="actions" style={{ alignItems: 'center' }}>
        <BusyButton aria-label="Publish selected sections" type="button" className="btn sm primary" busy={bulkActionBusy} onClick={() => onAction('publish')}>
          Publish
        </BusyButton>
        <BusyButton type="button" className="btn sm" busy={bulkActionBusy} onClick={() => onAction('unpublish')}>
          Set Draft
        </BusyButton>
        <BusyButton type="button" className="btn sm" busy={bulkActionBusy} onClick={() => onAction('split')}>
          Auto-Split
        </BusyButton>
        <BusyButton type="button" className="btn sm" busy={bulkActionBusy} onClick={() => onAction('reformat')}>
          Clean &amp; Format
        </BusyButton>
        <BusyButton type="button" className="btn sm" busy={bulkActionBusy} onClick={() => onAction('reextract')}>
          Re-Extract / OCR
        </BusyButton>
        <select
          aria-label="Move selected sections to chapter"
          style={{ width: 'auto', padding: '.25rem .45rem', fontSize: '.82rem' }}
          value={bulkMoveChapId}
          onChange={(e) => setBulkMoveChapId(e.target.value)}
        >
          {allChapters.map((c) => <option key={c.id} value={c.id}>{c.code_prefix} — {c.title}</option>)}
        </select>
        <BusyButton aria-label="Move selected sections" type="button" className="btn sm" busy={bulkActionBusy || !bulkMoveChapId} onClick={() => onAction('move_chapter')}>
          Move
        </BusyButton>
        <BusyButton aria-label="Delete selected sections" type="button" className="btn sm danger" busy={bulkActionBusy} onClick={() => onAction('delete')}>
          Delete
        </BusyButton>
        <BusyButton type="button" className="btn sm" busy={bulkActionBusy} onClick={() => setSelectedIds(new Set())}>
          Clear
        </BusyButton>
      </div>
    </div>
  );
}

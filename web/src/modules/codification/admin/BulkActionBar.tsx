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
import type { BulkAction, CodeChapter } from '../types.js';
import type { Selection } from './useSelection.js';

/** Actions on the ticked sections. */
interface BulkActionBarProps {
  selection: Selection;
  allChapters: CodeChapter[];
  onAction: (action: BulkAction) => void;
}

export default function BulkActionBar({ selection, allChapters, onAction }: BulkActionBarProps) {
  const { selectedIds, setSelectedIds, bulkMoveChapId, setBulkMoveChapId, bulkActionBusy } = selection;
  if (!selectedIds.size) return null;
  return (
    <div className="code-lib-bulk-bar box-info box-pad cluster-between gap-below" role="region" aria-label="Bulk City Code actions">
      <strong>{selectedIds.size} selected</strong>
      <div className="actions">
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
        <label className="cluster-center">Move to chapter
          <select
            className="fit-width"
            value={bulkMoveChapId}
            onChange={(e) => setBulkMoveChapId(e.target.value)}
          >
            {allChapters.map((c) => <option key={c.id} value={c.id}>{c.code_prefix} — {c.title}</option>)}
          </select>
        </label>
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

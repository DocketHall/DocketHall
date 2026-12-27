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
import Tag from '../../../core/Tag.jsx';
import DataTable from '../../../core/DataTable.jsx';
import StatusBadge from '../../../core/StatusBadge.jsx';
import { collectChapterSectionIds } from './bulkBatches.js';
import ChapterActions, { type ChapterActionsProps } from './ChapterActions.jsx';
import { renderAdminSectionRows } from './SectionRows.jsx';
import type { AdminView } from '../types.js';

/** One chapter with its section table. */
interface ChapterCardProps extends Omit<ChapterActionsProps, 'loadCode'> {
  view: AdminView;
}

export default function ChapterCard({ chapter: c, view, selection, showToast, setEditingChapter }: ChapterCardProps) {
  const { search, selectedIds, expandedChapters, setExpandedChapters, loadCode } = view;
  const { toggleSelectChapter } = selection;
  const chapAllIds = collectChapterSectionIds(c);
  const chapAllSelected = chapAllIds.length > 0 && chapAllIds.every((id) => selectedIds.has(id));
  const isChapOpen = Boolean(search.trim()) || !!expandedChapters[c.id];
  const panelId = `chapter-panel-${c.id}`;
  return (
    <div className="card">
      <div className="cluster-between">
        <div className="cluster-center">
          <input
            type="checkbox"
            className="fit-width"
            aria-label={`Select all sections in ${c.code_prefix}`}
            checked={chapAllSelected}
            onChange={() => toggleSelectChapter(c)}
          />
          <button
            type="button"
            aria-expanded={isChapOpen}
            aria-controls={panelId}
            onClick={() => setExpandedChapters((prev) => ({ ...prev, [c.id]: !isChapOpen }))}
            className="link-btn strong cluster-center"
          >
            <span aria-hidden="true">{isChapOpen ? '▾' : '▸'}</span>
            <Tag>{c.code_prefix}</Tag>
            <span>{c.title}</span>
            <StatusBadge kind="publication" status={c.is_published !== false ? 'published' : 'hidden'} />
            <span className="muted">({(c.sections || []).length} top-level)</span>
          </button>
        </div>
        <ChapterActions chapter={c} selection={selection} loadCode={loadCode} showToast={showToast} setEditingChapter={setEditingChapter} />
      </div>
      {isChapOpen && (
        <div
          id={panelId}
          role="region"
          aria-label={`Sections in ${c.code_prefix} ${c.title}`}
          tabIndex={0}
          className="gap-above scroll-x"
        >
          <DataTable aria-label={`Sections in ${c.code_prefix} ${c.title}`}>
            <thead>
              <tr><th scope="col" className="input-xs"><span className="sr-only">Select</span></th><th scope="col">Section</th><th scope="col">Title</th><th scope="col">Status</th><th scope="col">PDF / Text</th><th scope="col">Actions</th></tr>
            </thead>
            <tbody>
              {renderAdminSectionRows(view, c.sections || [], 0)}
            </tbody>
          </DataTable>
        </div>
      )}
    </div>
  );
}

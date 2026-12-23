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
import StatusBadge from '../../../core/StatusBadge.jsx';
import { collectChapterSectionIds } from './bulkBatches.js';
import ChapterActions from './ChapterActions.jsx';
import { renderAdminSectionRows } from './SectionRows.jsx';

/** One chapter with its section table. */
export default function ChapterCard({ chapter: c, view, selection, showToast, setEditingChapter }) {
  const { search, selectedIds, expandedChapters, setExpandedChapters, loadCode } = view;
  const { toggleSelectChapter } = selection;
  const chapAllIds = collectChapterSectionIds(c);
  const chapAllSelected = chapAllIds.length > 0 && chapAllIds.every((id) => selectedIds.has(id));
  const isChapOpen = Boolean(search.trim()) || !!expandedChapters[c.id];
  const panelId = `chapter-panel-${c.id}`;
  return (
    <div className="card">
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '.6rem', flexWrap: 'wrap' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '.6rem', flexWrap: 'wrap' }}>
          <input
            type="checkbox"
            style={{ width: 'auto' }}
            aria-label={`Select all sections in ${c.code_prefix}`}
            checked={chapAllSelected}
            onChange={() => toggleSelectChapter(c)}
          />
          <button
            type="button"
            aria-expanded={isChapOpen}
            aria-controls={panelId}
            onClick={() => setExpandedChapters((prev) => ({ ...prev, [c.id]: !isChapOpen }))}
            style={{
              background: 'none',
              border: 'none',
              padding: '.15rem 0',
              margin: 0,
              cursor: 'pointer',
              font: 'inherit',
              fontWeight: 700,
              fontSize: '1rem',
              color: 'inherit',
              display: 'inline-flex',
              alignItems: 'center',
              gap: '.55rem',
              flexWrap: 'wrap',
              textAlign: 'left',
            }}
          >
            <span aria-hidden="true" style={{ width: '1rem', display: 'inline-block' }}>{isChapOpen ? '▾' : '▸'}</span>
            <span className="badge neutral">{c.code_prefix}</span>
            <span>{c.title}</span>
            <StatusBadge status={c.is_published !== false ? 'published' : 'hidden'} />
            <span className="muted" style={{ fontWeight: 400 }}>({(c.sections || []).length} top-level)</span>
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
          style={{ marginTop: '.85rem', overflowX: 'auto' }}
        >
          <DataTable aria-label={`Sections in ${c.code_prefix} ${c.title}`}>
            <thead>
              <tr><th scope="col" style={{ width: 32 }}><span className="sr-only">Select</span></th><th scope="col">Section</th><th scope="col">Title</th><th scope="col">Status</th><th scope="col">PDF / Text</th><th scope="col">Actions</th></tr>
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

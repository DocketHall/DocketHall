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
import LoadingSkeleton from '../../../core/LoadingSkeleton.jsx';
import ImportProblems from '../ImportProblems.jsx';
import AddChapterForm from './AddChapterForm.jsx';
import AddSectionForm from './AddSectionForm.jsx';
import BulkActionBar from './BulkActionBar.jsx';
import ChapterCard from './ChapterCard.jsx';

/** The search box, the forms that add a chapter or section, and the chapters. */
export default function CodeTreeTab({ data, view, selection, chapterForm, sectionForm, onBulkAction, showToast, setEditingChapter }) {
  const { allChapters, chapters, loading, loadErr, search, setSearch } = data;
  const { bulkProblems } = selection;
  return (
    <>
      {/* SEARCH + MANUAL ADD */}
      <div className="card">
        <div className="row" style={{ marginBottom: '.85rem', alignItems: 'flex-end' }}>
          <div className="field" style={{ flex: 2, minWidth: '220px' }}>
            <label htmlFor="code-admin-search">Search City Code</label>
            <input id="code-admin-search" type="search" placeholder="Search by section #, title, ordinance, or text..." value={search} onChange={(e) => setSearch(e.target.value)} />
          </div>
        </div>

        <AddChapterForm form={chapterForm} />

        <AddSectionForm form={sectionForm} allChapters={allChapters} />
        <p className="muted" style={{ margin: '.4rem 0 0', fontSize: '.84rem' }}>New sections start as drafts. Residents see them after you publish.</p>
      </div>

      {/* BULK ACTION BAR WHEN ROWS ARE SELECTED */}
      <BulkActionBar selection={selection} allChapters={allChapters} onAction={onBulkAction} />

      {bulkProblems && <ImportProblems failed={bulkProblems.failed} warnings={bulkProblems.warnings} />}

      {loading && <LoadingSkeleton variant="table" label="Loading City Code…" />}
      {!loading && !loadErr && !chapters.length && (
        <p className="muted">{search.trim() ? 'No sections match your search.' : 'No chapters yet. Add one above or use the import studio.'}</p>
      )}

      {chapters.map(c => (
        <ChapterCard key={c.id} chapter={c} view={view} selection={selection} showToast={showToast} setEditingChapter={setEditingChapter} />
      ))}
    </>
  );
}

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
import type useBacklogFilters from './useBacklogFilters.js';
import { SEARCH_LENGTH } from '../../../core/searchWords.js';

interface BacklogFilterBarProps {
  filters: ReturnType<typeof useBacklogFilters>;
  bodies: string[];
}

export default function BacklogFilterBar({ filters, bodies }: BacklogFilterBarProps) {
  const {
    search, setSearch, statusFilter, setStatusFilter, bodyFilter, setBodyFilter, folderFilter, setFolderFilter,
    folderOptions,
  } = filters;
  return (
    <div className="row gap-below">
      <div className="field field-md">
        <label htmlFor="backlog-search">Search</label>
        <input id="backlog-search" maxLength={SEARCH_LENGTH} type="search" placeholder="Filter todos &amp; backlog…" value={search} onChange={(e) => setSearch(e.target.value)} />
      </div>
      <div className="field field-sm">
        <label htmlFor="backlog-filter-status">Status</label>
        <select id="backlog-filter-status" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
          <option value="open">Open / Active</option>
          <option value="due">Due Now</option>
          <option value="recurring">Recurring Only</option>
          <option value="done">Completed</option>
          <option value="all">All</option>
        </select>
      </div>
      <div className="field field-md">
        <label htmlFor="backlog-filter-body">Target Body</label>
        <select id="backlog-filter-body" value={bodyFilter} onChange={(e) => setBodyFilter(e.target.value)}>
          <option value="">All Bodies</option>
          {bodies.map(b => <option key={b} value={b}>{b}</option>)}
        </select>
      </div>
      <div className="field field-md">
        <label htmlFor="backlog-filter-folder">Folder</label>
        <select id="backlog-filter-folder" value={folderFilter} onChange={(e) => setFolderFilter(e.target.value)}>
          <option value="">All Folders</option>
          <option value="__unfiled__">Unfiled</option>
          {folderOptions.map(f => <option key={f} value={f}>{f}</option>)}
        </select>
      </div>
    </div>
  );
}

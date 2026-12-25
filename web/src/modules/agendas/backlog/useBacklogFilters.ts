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

import { useMemo, useState } from 'react';
import { todayIso } from '../../../core/api.js';
import type { BacklogItem } from '../types.js';

const isDueBy = (it: BacklogItem, today: string) => {
  if (it.todo_status === 'done') return false;
  if (!it.target_date) return it.recurrence === 'every_agenda';
  return it.target_date <= today;
};

const STATUS_TESTS: Record<string, (it: BacklogItem, today: string) => boolean | undefined> = {
  open: (it) => it.todo_status !== 'done',
  done: (it) => it.todo_status === 'done',
  due: isDueBy,
  recurring: (it) => Boolean(it.recurrence && it.recurrence !== 'none'),
};

function inFolder(it: BacklogItem, folderFilter: string) {
  if (!folderFilter) return true;
  const folder = (it.folder || '').trim();
  return folderFilter === '__unfiled__' ? !folder : folder === folderFilter;
}

const hasText = (it: BacklogItem, q: string) => !q
  || [it.title, it.description, it.assigned_to, it.folder].some((v) => (v || '').toLowerCase().includes(q));

export default function useBacklogFilters(items: BacklogItem[]) {
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('open');
  const [bodyFilter, setBodyFilter] = useState('');
  const [folderFilter, setFolderFilter] = useState('');

  const folderOptions = useMemo(() => {
    const set = new Set<string>();
    for (const it of items) {
      if ((it.folder || '').trim()) set.add(it.folder.trim());
    }
    return Array.from(set).sort((a, b) => a.localeCompare(b));
  }, [items]);

  const filteredItems = useMemo(() => {
    const q = search.trim().toLowerCase();
    const today = todayIso();
    const statusTest = STATUS_TESTS[statusFilter];
    return items.filter(it => (
      (!statusTest || statusTest(it, today))
      && (!bodyFilter || it.target_body === bodyFilter)
      && inFolder(it, folderFilter)
      && hasText(it, q)
    ));
  }, [items, search, statusFilter, bodyFilter, folderFilter]);

  return {
    search, setSearch, statusFilter, setStatusFilter, bodyFilter, setBodyFilter, folderFilter, setFolderFilter,
    folderOptions, filteredItems,
  };
}

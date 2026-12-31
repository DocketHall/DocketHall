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


import { useCallback, useEffect, useState } from 'react';
import { api } from '../../../core/api.js';
import type { CodeRevision } from '../types.js';
import type { SectionRevisionOut } from '../../../core/apiTypes/index.js';

export function useRevisions(sectionId: number) {
  const [revisions, setRevisions] = useState<CodeRevision[]>([]);
  const [revisionsErr, setRevisionsErr] = useState('');

  const loadRevisions = useCallback(async () => {
    try {
      const list = await api<SectionRevisionOut[]>(`/api/codification/sections/${sectionId}/revisions`);
      setRevisions(Array.isArray(list) ? list : []);
      setRevisionsErr('');
    } catch (err) {
      // api() rejects with an Error.
      setRevisionsErr((err as Error).message || 'The revision history could not be loaded.');
    }
  }, [sectionId]);

  useEffect(() => {
    void loadRevisions();
  }, [loadRevisions]);

  return { revisions, revisionsErr, loadRevisions };
}

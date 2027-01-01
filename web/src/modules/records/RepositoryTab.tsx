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

import RepositoryFilters from './RepositoryFilters.jsx';
import RecordsList from './RecordsList.jsx';
import type { ReactNode } from 'react';
import type { useRecordLists } from './useRecordLists.js';
import type { RepositoryRecord } from './types.js';

type Lists = ReturnType<typeof useRecordLists>;

export default function RepositoryTab({ filters, list, pg, selected, openDetail, children }: Pick<Lists, 'filters' | 'list' | 'pg'> & {
  selected: RepositoryRecord | null;
  openDetail: (rec: RepositoryRecord) => void;
  /** The panel of the open record. */
  children: ReactNode;
}) {
  return (
    <>
      <RepositoryFilters filters={filters} />

      <div className={`split-detail-layout${selected ? '' : ' single'}`}>
        <RecordsList list={list} pg={pg} selected={selected} openDetail={openDetail} />

        {children}
      </div>
    </>
  );
}

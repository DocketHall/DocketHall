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
import RecordDetail from './RecordDetail.jsx';
import type { UserPayload } from '../../core/types.js';
import type { useRecordActions } from './useRecordActions.js';
import type { useRecordLists } from './useRecordLists.js';
import type { useSelectedRecord } from './useSelectedRecord.js';
import type { RepositoryRecord } from './types.js';

export default function RepositoryTab({ me, lists, record, actions, canManage, openDetail, closeDetail }: {
  me?: UserPayload | null;
  lists: ReturnType<typeof useRecordLists>;
  record: ReturnType<typeof useSelectedRecord>;
  actions: ReturnType<typeof useRecordActions>;
  canManage: boolean;
  openDetail: (rec: RepositoryRecord) => void;
  closeDetail: () => void;
}) {
  const { selected, editForm } = record;
  return (
    <>
      <RepositoryFilters filters={lists.filters} />

      <div className={`split-detail-layout${selected ? '' : ' single'}`}>
        <RecordsList list={lists.list} pg={lists.pg} selected={selected} openDetail={openDetail} />

        {selected && editForm && (
          <RecordDetail me={me} record={record} actions={actions} canManage={canManage} closeDetail={closeDetail} />
        )}
      </div>
    </>
  );
}

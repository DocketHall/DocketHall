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

import type { RepositoryRecord } from './types.js';
import TabList from '../../core/TabList.jsx';

/** Page title and the section tabs. */
export default function RecordsHeader({ tab, setTab, foiaOn, canManage, items, hasMore }: {
  tab: string;
  setTab: (tab: string) => void;
  foiaOn: boolean;
  canManage: boolean;
  items: RepositoryRecord[];
  hasMore: boolean;
}) {
  return (
    <>
      <div>
        <h1 className="flush">{tab === 'foia' ? 'FOIA / Public Records' : 'Contracts & Resolutions'}</h1>
        <p className="muted subtitle">
          {tab === 'foia'
            ? 'Track public records requests from intake to response.'
            : 'Central archive for city contracts, resolutions, ordinances, agreements, and renewal tracking.'}
        </p>
      </div>

      <TabList
        label="Public records sections"
        tab={tab}
        onTab={setTab}
        tabs={[
          ['repository', `Document Repository (${items.length}${hasMore ? '+' : ''})`],
          foiaOn && ['foia', 'FOIA / Data Requests'],
          canManage && ['add', '+ Add Record'],
          canManage && ['notifications', 'Email Notifications'],
        ]}
      />
    </>
  );
}

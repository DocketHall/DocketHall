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

import { handleTabListKeyDown } from '../../core/a11y.js';
import type { RepositoryRecord } from './types.js';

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

      <div className="tabs" role="tablist" aria-label="Public records sections" onKeyDown={handleTabListKeyDown}>
        <button role="tab" aria-selected={tab === 'repository'} tabIndex={tab === 'repository' ? 0 : -1} type="button" className={`btn sm${tab === 'repository' ? ' active' : ''}`} onClick={() => setTab('repository')}>
          Document Repository ({items.length}{hasMore ? '+' : ''})
        </button>
        {foiaOn && (
          <button role="tab" aria-selected={tab === 'foia'} tabIndex={tab === 'foia' ? 0 : -1} type="button" className={`btn sm${tab === 'foia' ? ' active' : ''}`} onClick={() => setTab('foia')}>
            FOIA / Data Requests
          </button>
        )}
        {canManage && (
          <button role="tab" aria-selected={tab === 'add'} tabIndex={tab === 'add' ? 0 : -1} type="button" className={`btn sm${tab === 'add' ? ' active' : ''}`} onClick={() => setTab('add')}>
            + Add Record
          </button>
        )}
        {canManage && (
          <button role="tab" aria-selected={tab === 'notifications'} tabIndex={tab === 'notifications' ? 0 : -1} type="button" className={`btn sm${tab === 'notifications' ? ' active' : ''}`} onClick={() => setTab('notifications')}>
            Email Notifications
          </button>
        )}
      </div>
    </>
  );
}

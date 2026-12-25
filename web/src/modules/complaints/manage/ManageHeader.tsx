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

import { handleTabListKeyDown } from '../../../core/a11y.js';
import type { Ref } from 'react';

export function ManageHeading({ tab, novOn, headingRef }: { tab: string; novOn: boolean; headingRef: Ref<HTMLHeadingElement> }) {
  return (
    <div>
      <h1 ref={headingRef} tabIndex={-1} className="flush">
        {tab === 'work_orders'
          ? 'Work Orders'
          : tab === 'assets'
            ? 'Assets & Preventive Maintenance'
            : 'Complaint Queue & Investigations'}
      </h1>
      <p className="muted gap-above-sm flush-bottom">
        {tab === 'work_orders'
          ? 'Assign, schedule, and track 311 maintenance and field work orders.'
          : tab === 'assets'
            ? 'Manage municipal infrastructure assets, inspection schedules, and preventive maintenance.'
            : `Review resident complaints${novOn ? ', schedule code reinspections, and issue Notices of Violation' : ' and schedule code reinspections'}.`}
      </p>
    </div>
  );
}

export function ManageTabs({ tab, setTab, count }: { tab: string; setTab: (tab: string) => void; count: number }) {
  return (
    <div className="tabs" role="tablist" aria-label="Complaint management sections" onKeyDown={handleTabListKeyDown}>
      <button role="tab" aria-selected={tab === 'queue'} tabIndex={tab === 'queue' ? 0 : -1} type="button" className={`btn sm${tab === 'queue' ? ' active' : ''}`} onClick={() => setTab('queue')}>
        Complaint Queue ({count})
      </button>
      <button role="tab" aria-selected={tab === 'reinspection'} tabIndex={tab === 'reinspection' ? 0 : -1} type="button" className={`btn sm${tab === 'reinspection' ? ' active' : ''}`} onClick={() => setTab('reinspection')}>
        Reinspection &amp; Deadlines
      </button>
      <button role="tab" aria-selected={tab === 'intake'} tabIndex={tab === 'intake' ? 0 : -1} type="button" className={`btn sm${tab === 'intake' ? ' active' : ''}`} onClick={() => setTab('intake')}>
        + Log Oral / Staff Complaint
      </button>
    </div>
  );
}

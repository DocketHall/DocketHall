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

import type { Ref } from 'react';
import TabList from '../../../core/TabList.jsx';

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
    <TabList
      label="Complaint management sections"
      tab={tab}
      onTab={setTab}
      tabs={[
        ['queue', `Complaint Queue (${count})`],
        ['reinspection', 'Reinspection & Deadlines'],
        ['intake', '+ Log Oral / Staff Complaint'],
      ]}
    />
  );
}

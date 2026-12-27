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
import TabList from '../../../core/TabList.jsx';

interface WorkflowTabsProps {
  activeTab: string;
  isMeetingStage: boolean;
  setTab: (tab: string) => void;
}

export default function WorkflowTabs({ activeTab, isMeetingStage, setTab }: WorkflowTabsProps) {
  return (
    <TabList
      label="Agenda workflow stages"
      tab={isMeetingStage ? 'meeting' : activeTab}
      onTab={(next) => setTab(next !== 'meeting' ? next : activeTab === 'minutes' ? 'minutes' : 'live')}
      tabs={[
        ['edit', '1. Build & Items'],
        ['contents', '2. Packet & Publish'],
        ['meeting', '3. Meeting & Minutes'],
      ]}
    />
  );
}

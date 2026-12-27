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
import Tag from '../../../core/Tag.jsx';

interface AgendaListTabsProps {
  tab: string;
  setTab: (tab: string) => void;
  agendaCount: number;
  queueOn: boolean;
  queueLabel: string;
  queueCount: number;
}

export default function AgendaListTabs({ tab, setTab, agendaCount, queueOn, queueLabel, queueCount }: AgendaListTabsProps) {
  return (
    <TabList
      label="Agendas filter tabs"
      tab={tab}
      onTab={setTab}
      tabs={[
        ['agendas', `Agendas (${agendaCount})`],
        queueOn && ['queue', <><span>{queueLabel}</span>{queueCount > 0 && (<Tag tone="warn">{queueCount}</Tag>)}</>],
        ['create', '+ New Agenda'],
      ]}
    />

  );
}

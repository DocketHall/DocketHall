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
import TabList from '../TabList.jsx';
import type { AccountData, AccountPart } from '../componentTypes.js';

interface AccountTabsProps {
  tab: string;
  setTab: (tab: string) => void;
  parts: AccountPart[];
  data: AccountData;
}

export default function AccountTabs({ tab, setTab, parts, data }: AccountTabsProps) {
  // Every name asked for here is a list.
  const countOf = (list: string) => ((data[list] || []) as unknown[]).length;
  return (
    <div className="card box-pad-sm">
      <div className="cluster-between">
        <TabList
          label="Account settings sections"
          className="flush-bottom"
          prefix="account"
          tab={tab}
          onTab={setTab}
          tabs={[
            ['all', 'All Activity'],
            ...parts.map(({ tab: own }) => own && ([own.id, `${own.label} (${countOf(own.list)})`] as const)),
            ['bills', `Bills & Citations (${countOf('bills')})`],
            ['forms', `Forms & Alerts (${countOf('form_submissions') + countOf('subscriptions')})`],
          ]}
        />
        <div className="cluster">
          {parts.map(({ moduleId, shortcut }) => shortcut && <a key={moduleId} className="btn sm" href={shortcut.href}>{shortcut.label}</a>)}
        </div>
      </div>
    </div>
  );
}

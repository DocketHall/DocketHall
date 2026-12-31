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
import TabList from '../../core/TabList.jsx';
import Tag from '../../core/Tag.jsx';
import type { DeadlineRuleOut } from '../../core/apiTypes/index.js';
import type { SlaSummary } from './types.js';

interface SlaTabsProps {
  tab: string;
  setTab: (tab: string) => void;
  summary: SlaSummary;
  rules: DeadlineRuleOut[];
}

export default function SlaTabs({ tab, setTab, summary, rules }: SlaTabsProps) {
  return (
    <TabList
      label="SLA and escalation sections"
      prefix="sla"
      tab={tab}
      onTab={setTab}
      tabs={[
        ['alerts', <><span>Active Alerts</span>{summary.total > 0 && (<Tag tone={summary.overdue > 0 ? 'danger' : 'warn'}>{summary.total}</Tag>)}</>],
        ['rules', `SLA Rules (${rules.length})`],
      ]}
    />
  );
}

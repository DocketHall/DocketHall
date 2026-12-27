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
import type { Ledger } from '../componentTypes.js';

interface BillingTabsProps {
  tab: string;
  setTab: (tab: string) => void;
  fixedBillType: string;
  ledger: Ledger;
  lateFeesOn: boolean;
  billCount: number;
  hasMore: boolean;
}

export default function BillingTabs({ tab, setTab, fixedBillType, ledger, lateFeesOn, billCount, hasMore }: BillingTabsProps) {
  return (
    <TabList
      label="Billing sections"
      prefix="billing"
      tab={tab}
      onTab={setTab}
      tabs={[
        ['ledger', `Bills & Ledger (${billCount}${hasMore ? '+' : ''})`],
        fixedBillType !== 'utility' && ['create', ledger.create],
        lateFeesOn && ['tools', fixedBillType === 'utility' ? 'Late Fees' : 'CSV Import & Late Fees'],
        ['reconciliation', 'GL & Reconciliation'],
      ]}
    />
  );
}

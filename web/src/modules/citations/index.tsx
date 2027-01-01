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
import BillingManagePage from '../../core/BillingManagePage.jsx';
import { useTab } from '../../core/address.js';
import CitationsContestsTab from './CitationsContestsTab.jsx';

const CITATION_VIEW_META: Record<string, { title: string; subtitle: string }> = {
  ledger: {
    title: 'Citations Ledger',
    subtitle: 'Search municipal and parking citations, record payments, and print PDF notices.',
  },
  create: {
    title: 'Issue Citation',
    subtitle: 'Create a new parking or municipal code citation payable online.',
  },
  tools: {
    title: 'CSV Import & Late Fees',
    subtitle: 'Bulk-import citations from CSV and apply overdue late-fee aging.',
  },
  reconciliation: {
    title: 'GL Reconciliation',
    subtitle: 'Review collected vs. outstanding citation revenue by GL account.',
  },
};

const VIEWS = [...Object.keys(CITATION_VIEW_META), 'contests'];

function CitationsManageWrapper() {
  const [tab] = useTab('citations-manage', VIEWS);
  if (tab === 'contests') {
    return <CitationsContestsTab />;
  }
  const meta = CITATION_VIEW_META[tab];
  return (
    <BillingManagePage
      fixedBillType="citation"
      pageTitle={meta.title}
      pageSubtitle={meta.subtitle}
      sectionKey="citations-manage"
      hideTabs
    />
  );
}

const citationsModule = {
  id: 'citations',
  advancedSections: ['citations-manage/tools', 'citations-manage/reconciliation'],
  prefNavItems: [],
  routes: [
    { path: 'citations-manage/:tab?', permission: 'citations.manage', component: CitationsManageWrapper },
  ],
};

export default citationsModule;

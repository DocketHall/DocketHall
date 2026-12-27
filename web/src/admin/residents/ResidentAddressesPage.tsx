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
import { tabPanelAttrs } from '../../core/a11y.js';
import { usePageTitle } from '../../core/pageTitle.js';
import { useUrlTab } from '../../core/useUrlTab.js';
import RequestsTab from './RequestsTab.jsx';
import RulesTab from './RulesTab.jsx';
import VerifiedTab from './VerifiedTab.jsx';

const LABELS: Record<string, string> = { requests: 'To Check', verified: 'Verified', rules: 'Rules' };
const PANELS: Record<string, React.ComponentType> = { requests: RequestsTab, verified: VerifiedTab, rules: RulesTab };

interface ResidentAddressesPageProps {
  canVerifyAddresses?: boolean;
  canManageSettings?: boolean;
  initialTab?: string;
}

/** Where staff check residents' addresses, and set who counts as a resident. */
export default function ResidentAddressesPage({ canVerifyAddresses, canManageSettings, initialTab = '' }: ResidentAddressesPageProps) {
  const tabs = [...(canVerifyAddresses ? ['requests', 'verified'] : []), ...(canManageSettings ? ['rules'] : [])];
  const [tab, setTab] = useUrlTab('resident-addresses', tabs, tabs[0], initialTab);
  usePageTitle(LABELS[tab]);
  const Panel = PANELS[tab];
  return (
    <section id="section-resident-addresses">
      <h1>Resident Addresses</h1>
      <TabList label="Resident address sections" prefix="residents" tab={tab} onTab={setTab} tabs={tabs.map((id) => [id, LABELS[id]] as const)} />
      <div {...tabPanelAttrs('residents', tab)}>
        <Panel />
      </div>
    </section>
  );
}

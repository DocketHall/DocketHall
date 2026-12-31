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
import { tabPanelAttrs } from '../../core/a11y.js';
import { useTab } from '../../core/address.js';
import Kept from '../../core/Kept.jsx';
import { usePageTitle } from '../../core/pageTitle.js';
import BrandingCard from './BrandingCard.jsx';
import PrefsTabs from './PrefsTabs.jsx';
import SystemUpdatesCard from './SystemUpdatesCard.jsx';

const GENERAL_TABS = ['identity', 'homepage', 'theme'];
const GENERAL_TABS_WITH_UPDATES = [...GENERAL_TABS, 'updates'];
const PAGE_TITLES: Record<string, string> = { identity: 'Identity & Footer', homepage: 'Homepage Text & Alerts', theme: 'Color Theme', updates: 'System Updates' };

interface GeneralPrefsPageProps {
  user?: { can_manage_infra?: boolean } | null;
}

export default function GeneralPrefsPage({ user = null }: GeneralPrefsPageProps) {
  const canManageInfra = user?.can_manage_infra !== false;
  const visibleTabs = canManageInfra ? GENERAL_TABS_WITH_UPDATES : GENERAL_TABS;
  const [tab, setTab] = useTab('preferences-general', visibleTabs);
  usePageTitle(PAGE_TITLES[tab]);

  return (
    <section id="section-preferences-general">
      <h1>General &amp; Branding</h1>
        <PrefsTabs tab={tab} setTab={setTab} canManageInfra={canManageInfra} />
      <div {...tabPanelAttrs('prefs', tab)}>

      <Kept shown={tab !== 'updates'}><BrandingCard tab={tab} /></Kept>

      {tab === 'updates' && canManageInfra && <SystemUpdatesCard />}
      </div>
    </section>
  );
}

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
import { useUrlTab } from '../../core/useUrlTab.js';
import BusyButton from '../../core/BusyButton.jsx';
import { usePageTitle } from '../../core/pageTitle.js';
import HomeServiceCards from './HomeServiceCards.jsx';
import HomepageTab from './HomepageTab.jsx';
import PrefsTabs from './PrefsTabs.jsx';
import IdentityTab from './IdentityTab.jsx';
import SystemUpdatesCard from './SystemUpdatesCard.jsx';
import ThemeTab from './ThemeTab.jsx';
import { useBrandingForm } from './useBrandingForm.js';
import LoadError from '../../core/LoadError.jsx';
import type { BrandingChange } from './types.js';
import { useSpokenMessage } from '../../core/useSpokenMessage.js';

const GENERAL_TABS = ['identity', 'homepage', 'theme'];
const GENERAL_TABS_WITH_UPDATES = [...GENERAL_TABS, 'updates'];
const PAGE_TITLES: Record<string, string> = { identity: 'Identity & Footer', homepage: 'Homepage Text & Alerts', theme: 'Color Theme', updates: 'System Updates' };

interface GeneralPrefsPageProps {
  onBrandingChange?: (change: BrandingChange) => void;
  initialTab?: string;
  user?: { can_manage_infra?: boolean } | null;
}

export default function GeneralPrefsPage({ onBrandingChange, initialTab = '', user = null }: GeneralPrefsPageProps) {
  const canManageInfra = user?.can_manage_infra !== false;
  const visibleTabs = canManageInfra ? GENERAL_TABS_WITH_UPDATES : GENERAL_TABS;
  const {
    saved, form, setForm, setField, loadError, loadBranding, saving, handleSave, msg, timezoneInUse, images,
  } = useBrandingForm(onBrandingChange);
  useSpokenMessage(msg);
  const [tab, setTab] = useUrlTab('preferences-general', visibleTabs, 'identity', initialTab);
  usePageTitle(PAGE_TITLES[tab]);

  return (
    <section id="section-preferences-general">
      <h1>General &amp; Branding</h1>
        <PrefsTabs tab={tab} setTab={setTab} canManageInfra={canManageInfra} />
      <div {...tabPanelAttrs('prefs', tab)}>

      {tab !== 'updates' && (
        <div className="card">
          {loadError && (
            <LoadError message={`The current settings could not be loaded, so nothing can be saved yet. ${loadError}`} onRetry={loadBranding} />
          )}
          <form data-no-unsaved onSubmit={handleSave}>
            {tab === 'identity' && (
              <IdentityTab form={form} setField={setField} timezoneInUse={timezoneInUse} images={images} />
            )}

            {tab === 'homepage' && <HomepageTab form={form} setField={setField} />}

            {tab === 'theme' && <ThemeTab form={form} setForm={setForm} />}

            <div className="divided">
              <HomeServiceCards form={form} setForm={setForm} setField={setField} />
            </div>

            <BusyButton type="submit" className="btn primary" busy={!saved || saving}>
              {saving ? 'Saving…' : 'Save General Preferences'}
            </BusyButton>
            {msg.text && (
              <div className={msg.isError ? 'error-msg' : 'ok-msg'} role={msg.isError ? 'alert' : undefined}>{msg.text}</div>
            )}
          </form>
        </div>
      )}

      {tab === 'updates' && canManageInfra && <SystemUpdatesCard />}
      </div>
    </section>
  );
}

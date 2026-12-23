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
import { tabPanelAttrs } from './a11y.js';
import { useUrlTab } from './useUrlTab.js';
import BusyButton from './BusyButton.jsx';
import { usePageTitle } from './pageTitle.js';
import HomeServiceCards from './generalPrefs/HomeServiceCards.jsx';
import HomepageTab from './generalPrefs/HomepageTab.jsx';
import PrefsTabs from './generalPrefs/PrefsTabs.jsx';
import IdentityTab from './generalPrefs/IdentityTab.jsx';
import SystemUpdatesCard from './generalPrefs/SystemUpdatesCard.jsx';
import ThemeTab from './generalPrefs/ThemeTab.jsx';
import { useBrandingForm } from './generalPrefs/useBrandingForm.js';

const GENERAL_TABS = ['identity', 'homepage', 'theme'];
const GENERAL_TABS_WITH_UPDATES = [...GENERAL_TABS, 'updates'];

export default function GeneralPrefsPage({ onBrandingChange, initialTab = '', user = null }) {
  const canManageInfra = user?.can_manage_infra !== false;
  const visibleTabs = canManageInfra ? GENERAL_TABS_WITH_UPDATES : GENERAL_TABS;
  const {
    saved, form, setForm, setField, loadError, loadBranding, saving, handleSave, msg, timezoneInUse, images,
  } = useBrandingForm(onBrandingChange);
  const [tab, setTab] = useUrlTab('preferences-general', visibleTabs, 'identity', initialTab);
  usePageTitle({ identity: 'Identity & Footer', homepage: 'Homepage Text & Alerts', theme: 'Color Theme', updates: 'System Updates' }[tab]);

  return (
    <section id="section-preferences-general">
      <h1>General &amp; Branding</h1>
        <PrefsTabs tab={tab} setTab={setTab} canManageInfra={canManageInfra} />
      <div {...tabPanelAttrs('prefs', tab)}>

      {tab !== 'updates' && (
        <div className="card">
          {loadError && (
            <div className="error-msg" role="alert" style={{ marginBottom: '.75rem' }}>
              The current settings could not be loaded, so nothing can be saved yet. {loadError}{' '}
              <button type="button" className="btn sm" onClick={loadBranding}>Try again</button>
            </div>
          )}
          <form onSubmit={handleSave}>
            {tab === 'identity' && (
              <IdentityTab form={form} setField={setField} timezoneInUse={timezoneInUse} images={images} />
            )}

            {tab === 'homepage' && <HomepageTab form={form} setField={setField} />}

            {tab === 'theme' && <ThemeTab form={form} setForm={setForm} />}

            <hr style={{ border: 0, borderTop: '1px solid var(--cd-slate-200)', margin: '1rem 0' }} />
            <HomeServiceCards form={form} setForm={setForm} setField={setField} />

            <BusyButton type="submit" className="btn primary" busy={!saved || saving}>
              {saving ? 'Saving…' : 'Save General Preferences'}
            </BusyButton>
            {msg.text && (
              <div className={msg.isError ? 'error-msg' : 'ok-msg'} role={msg.isError ? 'alert' : 'status'}>{msg.text}</div>
            )}
          </form>
        </div>
      )}

      {tab === 'updates' && canManageInfra && <SystemUpdatesCard />}
      </div>
    </section>
  );
}

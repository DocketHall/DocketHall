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

import React, { useContext, useMemo } from 'react';
import { tabPanelAttrs } from './a11y.js';
import LoadingSkeleton from './LoadingSkeleton.jsx';
import { useUrlTab } from './useUrlTab.js';
import { FeaturesContext, isFeatureOn } from './features.js';
import { usePageTitle } from './pageTitle.js';
import AccountHeader from './myAccount/AccountHeader.jsx';
import AccountSections from './myAccount/AccountSections.jsx';
import AddressesCard from './myAccount/AddressesCard.jsx';
import AccountTabs from './myAccount/AccountTabs.jsx';
import ActivityTiles from './myAccount/ActivityTiles.jsx';
import ProfileCard from './myAccount/ProfileCard.jsx';
import UnpaidFeesCard from './myAccount/UnpaidFeesCard.jsx';
import { isInstalled, switchedOnParts } from './myAccount/accountParts.js';
import { unpaidItemsOf } from './myAccount/unpaidItems.js';
import { useAccountActions } from './myAccount/useAccountActions.js';
import { useAccountSummary } from './myAccount/useAccountSummary.js';

const SHARED_TITLES = { bills: 'Bills & Citations', forms: 'Forms & Alerts' };

export default function MyAccountPage({ me, onNavigate, initialTab = '' }) {
  const features = useContext(FeaturesContext);
  const switchedOn = useMemo(() => switchedOnParts((moduleId, key) => isFeatureOn(features, moduleId, key)), [features]);
  const ownTabs = switchedOn.flatMap((part) => part.tab || []);
  const tabs = useMemo(
    () => ['all', ...switchedOn.flatMap((part) => [part.tab, part.page]).filter(Boolean).map((t) => t.id), 'bills', 'forms'],
    [switchedOn],
  );
  const [tab, setTab] = useUrlTab('my-account', tabs, 'all', initialTab);
  usePageTitle(SHARED_TITLES[tab] || ownTabs.find((t) => t.id === tab)?.label);
  const account = useAccountSummary();
  const { data, loading, loadError, load } = account;
  const actions = useAccountActions(account);

  const parts = useMemo(
    () => switchedOn.filter((part) => isInstalled(part, data?.enabled_modules || [])),
    [switchedOn, data],
  );
  const unpaidItems = useMemo(() => unpaidItemsOf(data, parts), [data, parts]);

  if (loading && !data) {
    return (
      <div className="card">
        <h1>My Account</h1>
        <LoadingSkeleton variant="table" label="Loading your activity…" />
      </div>
    );
  }

  if (!data) {
    return (
      <div className="card">
        <h1>My Account</h1>
        <div className="error-msg" role="alert">
          {loadError} <button type="button" className="btn sm" onClick={load}>Try again</button>
        </div>
      </div>
    );
  }

  const user = data?.user || me || {};
  const displayName = [user.first_name, user.last_name].filter(Boolean).join(' ');

  const page = parts.find((part) => part.page?.id === tab)?.page;
  if (page) {
    return (
      <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr)', gap: '1rem' }}>
        <div>
          <h1 style={{ margin: 0 }}>{page.title}</h1>
          <p className="muted" style={{ margin: '.25rem 0 0' }}>{page.text}</p>
        </div>
        <page.Page userEmail={user.email || ''} />
      </div>
    );
  }

  return (
    <div>
      {loadError && (
        <div className="error-msg" role="alert">
          {loadError} This page may be out of date. <button type="button" className="btn sm" onClick={load}>Try again</button>
        </div>
      )}
      {data.unavailable?.length > 0 && (
        <div className="error-msg" role="alert">
          These could not be loaded, so what you see here may be incomplete: {data.unavailable.join(', ')}.{' '}
          <button type="button" className="btn sm" onClick={load}>Try again</button>
        </div>
      )}
      <AccountHeader
        user={user}
        displayName={displayName}
        parts={parts}
        loading={loading}
        load={load}
        sendingVerify={actions.sendingVerify}
        handleRequestVerification={actions.handleRequestVerification}
      />

      <ProfileCard account={account} actions={actions} />

      <AddressesCard addresses={user.addresses || []} onChange={account.setAddresses} />

      {unpaidItems.length > 0 && (
        <UnpaidFeesCard
          unpaidItems={unpaidItems}
          data={data}
          user={user}
          displayName={displayName}
          payingKey={actions.payingKey}
          handlePayOnline={actions.handlePayOnline}
          onNavigate={onNavigate}
          setTab={setTab}
        />
      )}

      <ActivityTiles parts={parts} data={data} onNavigate={onNavigate} setTab={setTab} />

      <AccountTabs tab={tab} setTab={setTab} parts={parts} data={data} />

      <div {...tabPanelAttrs('account', tab)} style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr)' }}>
        <AccountSections tab={tab} user={user} data={data} parts={parts} onNavigate={onNavigate} />
      </div>
    </div>
  );
}

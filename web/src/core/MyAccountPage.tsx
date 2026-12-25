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
import type { AccountData, AccountPart, AccountUser, Navigate } from './componentTypes.js';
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
import LoadError from './LoadError.jsx';

const SHARED_TITLES: Record<string, string> = { bills: 'Bills & Citations', forms: 'Forms & Alerts' };

interface MyAccountPageProps {
  me?: AccountUser | null;
  onNavigate: Navigate;
  initialTab?: string;
}

export default function MyAccountPage({ me, onNavigate, initialTab = '' }: MyAccountPageProps) {
  const features = useContext(FeaturesContext);
  const switchedOn = useMemo<AccountPart[]>(() => switchedOnParts((moduleId: string, key: string) => isFeatureOn(features, moduleId, key)), [features]);
  const ownTabs = switchedOn.flatMap((part) => part.tab || []);
  const tabs = useMemo(
    () => ['all', ...switchedOn.flatMap((part) => [part.tab, part.page]).filter(Boolean).map((t) => t!.id), 'bills', 'forms'],
    [switchedOn],
  );
  const [tab, setTab] = useUrlTab('my-account', tabs, 'all', initialTab);
  usePageTitle(SHARED_TITLES[tab] || ownTabs.find((t) => t.id === tab)?.label);
  // The hook's state starts as null, which strict checking reads as a summary that never arrives.
  const account = useAccountSummary() as Omit<ReturnType<typeof useAccountSummary>, 'data'> & { data: AccountData | null };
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
        <LoadError message={loadError} onRetry={load} />
      </div>
    );
  }

  const user = (data?.user || me || {}) as AccountUser; // the summary always says who it is for
  const displayName = [user.first_name, user.last_name].filter(Boolean).join(' ');

  const page = parts.find((part) => part.page?.id === tab)?.page;
  if (page) {
    return (
      <div className="single-column">
        <div>
          <h1 className="flush">{page.title}</h1>
          <p className="muted subtitle">{page.text}</p>
        </div>
        <page.Page userEmail={user.email || ''} />
      </div>
    );
  }

  return (
    <div>
      {loadError && (
        <LoadError message={`${loadError} This page may be out of date.`} onRetry={load} />
      )}
      {(data.unavailable?.length ?? 0) > 0 && (
        <LoadError message={`These could not be loaded, so what you see here may be incomplete: ${data.unavailable!.join(', ')}.`} onRetry={load} />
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

      <AddressesCard addresses={user.addresses || []} checks={data?.address_checks} onChange={account.setAddresses} />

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

      <div {...tabPanelAttrs('account', tab)} className="single-column">
        <AccountSections tab={tab} user={user} data={data} parts={parts} onNavigate={onNavigate} />
      </div>
    </div>
  );
}

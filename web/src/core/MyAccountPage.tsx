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

import React, { useContext, useEffect, useMemo, useRef, useState } from 'react';
import type { AccountPart, AccountUser, Navigate } from './componentTypes.js';
import { tabPanelAttrs } from './a11y.js';
import LoadingSkeleton from './LoadingSkeleton.jsx';
import { useUrlTab } from './useUrlTab.js';
import { FeaturesContext, isFeatureOn } from './features.js';
import { usePageTitle } from './pageTitle.js';
import AccountHeader from './myAccount/AccountHeader.jsx';
import AccountSections from './myAccount/AccountSections.jsx';
import AddressesCard from './myAccount/AddressesCard.jsx';
import PersonalAccessTokensCard from './myAccount/PersonalAccessTokensCard.jsx';
import AccountTabs from './myAccount/AccountTabs.jsx';
import ActivityTiles from './myAccount/ActivityTiles.jsx';
import TwoFactorCard from './myAccount/TwoFactorCard.jsx';
import ProfileCard from './myAccount/ProfileCard.jsx';
import UnpaidFeesCard from './myAccount/UnpaidFeesCard.jsx';
import { isInstalled, partsFor } from './myAccount/accountParts.js';
import { unpaidItemsOf } from './myAccount/unpaidItems.js';
import { useAccountActions } from './myAccount/useAccountActions.js';
import { useAccountSummary } from './myAccount/useAccountSummary.js';
import LoadError from './LoadError.jsx';
import { hasPermission } from './roles.js';

const SHARED_TITLES: Record<string, string> = { bills: 'Bills & Citations', forms: 'Forms & Alerts' };

interface MyAccountPageProps {
  me?: AccountUser | null;
  onNavigate: Navigate;
  initialTab?: string;
}

/** The address that messages may go to. */
const confirmedEmail = (user: AccountUser) => (user.email_verified && user.email) || '';

function TokensSection({ me }: { me?: AccountUser | null }) {
  return me?.personal_access_tokens_enabled && hasPermission(me, 'tokens.use') ? <PersonalAccessTokensCard /> : null;
}

/** Offered to staff. Someone who is staff no longer can still turn it off. */
function TwoFactorSection({ me }: { me?: AccountUser | null }) {
  const [changedTo, setChangedTo] = useState<boolean | null>(null);
  const enabled = changedTo ?? Boolean(me?.totp_enabled);
  if (!me || me.is_platform_support || !(me.does_staff_work || enabled)) return null;
  return <TwoFactorCard enabled={enabled} loaded onChanged={async () => setChangedTo(!enabled)} />;
}

export default function MyAccountPage({ me, onNavigate, initialTab = '' }: MyAccountPageProps) {
  const features = useContext(FeaturesContext);
  const switchedOn = useMemo<AccountPart[]>(() => partsFor(me, (moduleId: string, key: string) => isFeatureOn(features, moduleId, key)), [me, features]);
  const ownTabs = switchedOn.flatMap((part) => part.tab || []);
  const tabs = useMemo(
    () => ['all', ...switchedOn.flatMap((part) => [part.tab, part.page]).filter(Boolean).map((t) => t!.id), 'bills', 'forms'],
    [switchedOn],
  );
  const [tab, setTab] = useUrlTab('my-account', tabs, 'all', initialTab);
  usePageTitle(SHARED_TITLES[tab] || ownTabs.find((t) => t.id === tab)?.label);
  const account = useAccountSummary();
  const { data, loading, asking, loadError, reload } = account;
  const actions = useAccountActions(account);

  const parts = useMemo(
    () => switchedOn.filter((part) => isInstalled(part, data?.enabled_modules || [])),
    [switchedOn, data],
  );
  const unpaidItems = useMemo(() => unpaidItemsOf(data, parts), [data, parts]);
  const tabsRef = useRef<HTMLDivElement>(null);
  const page = parts.find((part) => part.page?.id === tab)?.page;
  const hasData = Boolean(data);

  useEffect(() => {
    if (!hasData || page || tab === 'all') return;
    tabsRef.current?.scrollIntoView?.({ behavior: 'smooth', block: 'start' });
  }, [hasData, page, tab]);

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
        <LoadError message={loadError} onRetry={reload} />
      </div>
    );
  }

  const user = (data?.user || me || {}) as AccountUser; // the summary always says who it is for
  const displayName = [user.first_name, user.last_name].filter(Boolean).join(' ');

  if (page) {
    return (
      <div className="single-column">
        <div>
          <h1 className="flush">{page.title}</h1>
          <p className="muted subtitle">{page.text}</p>
        </div>
        <page.Page userEmail={confirmedEmail(user)} />
      </div>
    );
  }

  return (
    <div>
      {loadError && (
        <LoadError message={`${loadError} This page may be out of date.`} onRetry={reload} />
      )}
      {(data.unavailable?.length ?? 0) > 0 && (
        <LoadError message={`These could not be loaded, so what you see here may be incomplete: ${data.unavailable.join(', ')}.`} onRetry={reload} />
      )}
      <AccountHeader
        user={user}
        displayName={displayName}
        parts={parts}
        loading={asking}
        load={reload}
        sendingVerify={actions.sendingVerify}
        handleRequestVerification={actions.handleRequestVerification}
      />

      <ProfileCard account={account} username={user.username} actions={actions} />

      <AddressesCard addresses={user.addresses || []} checks={data?.address_checks} onChange={account.setAddresses} />

      <TwoFactorSection me={me} />

      <TokensSection me={me} />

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

      <div ref={tabsRef}>
        <AccountTabs tab={tab} setTab={setTab} parts={parts} data={data} />

        <div {...tabPanelAttrs('account', tab)} className="single-column">
          <AccountSections tab={tab} user={user} data={data} parts={parts} onNavigate={onNavigate} />
        </div>
      </div>
    </div>
  );
}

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

import React, { useMemo } from 'react';
import { tabPanelAttrs } from './a11y.js';
import LoadingSkeleton from './LoadingSkeleton.jsx';
import { useUrlTab } from './useUrlTab.js';
import { ContractorProfileCard } from './registrySlots.js';
import { useFeature } from './features.js';
import { usePageTitle } from './pageTitle.js';
import AccountHeader from './myAccount/AccountHeader.jsx';
import AccountSections from './myAccount/AccountSections.jsx';
import AccountTabs from './myAccount/AccountTabs.jsx';
import ActivityTiles from './myAccount/ActivityTiles.jsx';
import ProfileCard from './myAccount/ProfileCard.jsx';
import UnpaidFeesCard from './myAccount/UnpaidFeesCard.jsx';
import { listsOf } from './myAccount/listsOf.js';
import { unpaidItemsOf } from './myAccount/unpaidItems.js';
import { useAccountActions } from './myAccount/useAccountActions.js';
import { useAccountSummary } from './myAccount/useAccountSummary.js';

const ACCOUNT_TABS = ['all', 'permits', 'contractor', 'complaints', 'reservations', 'records', 'bills', 'forms'];

export default function MyAccountPage({ me, onNavigate, initialTab = '' }) {
  const rentalsOn = useFeature('reservations', 'reservations');
  const foiaOn = useFeature('records', 'foia_requests');
  const contractorsOn = useFeature('licensing', 'contractors');
  const tabs = useMemo(() => ACCOUNT_TABS.filter(
    (t) => (t !== 'reservations' || rentalsOn) && (t !== 'records' || foiaOn) && (t !== 'contractor' || contractorsOn),
  ), [rentalsOn, foiaOn, contractorsOn]);
  const [tab, setTab] = useUrlTab('my-account', tabs, 'all', initialTab);
  usePageTitle({ reservations: 'Reservations', records: 'FOIA Requests', bills: 'Bills & Citations', forms: 'Forms & Alerts' }[tab]);
  const account = useAccountSummary();
  const { data, loading, loadError, load } = account;
  const actions = useAccountActions(account);

  const unpaidItems = useMemo(() => unpaidItemsOf(data, rentalsOn), [data, rentalsOn]);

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
  const counts = data?.counts || {};
  const enabled = new Set(data?.enabled_modules || []);
  const showRentals = enabled.has('reservations') && rentalsOn;
  const showFoia = enabled.has('records') && foiaOn;
  const showContractor = enabled.has('permits') && contractorsOn;
  const lists = listsOf(data);

  if (tab === 'contractor' && showContractor) {
    return (
      <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr)', gap: '1rem' }}>
        <div>
          <h1 style={{ margin: 0 }}>Contractor Registration</h1>
          <p className="muted" style={{ margin: '.25rem 0 0' }}>
            Register your business, upload insurance/COI and bond documents, and keep your municipal license up to date.
          </p>
        </div>
        <ContractorProfileCard userEmail={user.email || ''} />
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
      <AccountHeader
        user={user}
        displayName={displayName}
        rentalsOn={rentalsOn}
        foiaOn={foiaOn}
        loading={loading}
        load={load}
        sendingVerify={actions.sendingVerify}
        handleRequestVerification={actions.handleRequestVerification}
      />

      <ProfileCard account={account} actions={actions} />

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

      <ActivityTiles
        counts={counts}
        enabled={enabled}
        inspections={lists.inspections}
        showRentals={showRentals}
        showFoia={showFoia}
        onNavigate={onNavigate}
        setTab={setTab}
      />

      <AccountTabs
        tab={tab}
        setTab={setTab}
        showRentals={showRentals}
        showFoia={showFoia}
        counts={{
          reservations: lists.reservations.length,
          records: lists.recordsRequests.length,
          bills: lists.bills.length,
          forms: lists.formSubmissions.length + lists.subscriptions.length,
        }}
      />

      <div {...tabPanelAttrs('account', tab)} style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr)' }}>
        <AccountSections
          tab={tab}
          user={user}
          lists={lists}
          enabled={enabled}
          shows={{ showRentals, showFoia, showContractor }}
          contractorsOn={contractorsOn}
          onNavigate={onNavigate}
        />
      </div>
    </div>
  );
}

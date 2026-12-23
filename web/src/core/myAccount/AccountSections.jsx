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
import { ContractorProfileCard } from '../registrySlots.js';
import AccountBillsCard from './AccountBillsCard.jsx';
import FormsAndAlertsCard from './FormsAndAlertsCard.jsx';
import RecordsRequestsCard from './RecordsRequestsCard.jsx';
import ModuleListCard from './ModuleListCard.jsx';
import ReservationsCard from './ReservationsCard.jsx';
import ServicesCard from './ServicesCard.jsx';

/** The lists under the tabs; "All Activity" shows every one the city has turned on. */
export default function AccountSections({ tab, user, lists, enabled, shows, contractorsOn, onNavigate }) {
  const { permits, complaints, reservations, recordsRequests, bills, formSubmissions, subscriptions, moduleLists } = lists;
  const { showRentals, showFoia, showContractor } = shows;
  return (
    <>
      {tab === 'contractor' && showContractor && (
        <ContractorProfileCard userEmail={user.email || ''} />
      )}

      {tab === 'all' && (enabled.has('permits') || enabled.has('complaints')) && (
        <ServicesCard enabled={enabled} contractorsOn={contractorsOn} permits={permits} complaints={complaints} onNavigate={onNavigate} />
      )}

      {(tab === 'all' || tab === 'reservations') && showRentals && (
        <ReservationsCard user={user} reservations={reservations} />
      )}

      {(tab === 'all' || tab === 'records') && showFoia && (
        <RecordsRequestsCard user={user} recordsRequests={recordsRequests} />
      )}

      {(tab === 'all' || tab === 'bills') && <AccountBillsCard user={user} bills={bills} />}

      {(tab === 'all' || tab === 'forms') && (
        <FormsAndAlertsCard user={user} enabled={enabled} formSubmissions={formSubmissions} subscriptions={subscriptions} />
      )}

      {tab === 'all' && moduleLists.map((list) => list.items.length > 0 && <ModuleListCard key={list.id} list={list} />)}
    </>
  );
}

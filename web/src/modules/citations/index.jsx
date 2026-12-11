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
import { useUrlTab } from '../../core/useUrlTab.js';
import CitationsContestsTab from './CitationsContestsTab.jsx';

const CITATION_TABS = ['ledger', 'create', 'contests', 'tools', 'reconciliation'];

function CitationsManageWrapper({ initialTab = 'ledger' }) {
  const [section, setSection] = useUrlTab('citations-manage', CITATION_TABS, 'ledger', initialTab);

  return (
    <div style={{ display: 'grid', gap: '1rem' }}>
      <div className="tabs">
        <button
          type="button"
          className={`btn sm${section === 'ledger' ? ' active' : ''}`}
          onClick={() => setSection('ledger')}
        >
          Citations Ledger
        </button>
        <button
          type="button"
          className={`btn sm${section === 'create' ? ' active' : ''}`}
          onClick={() => setSection('create')}
        >
          Issue Citation
        </button>
        <button
          type="button"
          className={`btn sm${section === 'contests' ? ' active' : ''}`}
          onClick={() => setSection('contests')}
        >
          Contested &amp; Hearings
        </button>
        <button
          type="button"
          className={`btn sm${section === 'tools' ? ' active' : ''}`}
          onClick={() => setSection('tools')}
        >
          CSV Import &amp; Late Fees
        </button>
        <button
          type="button"
          className={`btn sm${section === 'reconciliation' ? ' active' : ''}`}
          onClick={() => setSection('reconciliation')}
        >
          GL Reconciliation
        </button>
      </div>

      {section === 'contests' ? (
        <CitationsContestsTab />
      ) : (
        <BillingManagePage
          fixedBillType="citation"
          pageTitle="Municipal & Parking Citations"
          pageSubtitle="Issue parking and code citations, review online contest/hearing requests, apply late fees, and track payments."
          initialTab={section}
          hideTabs
        />
      )}
    </div>
  );
}

const citationsModule = {
  id: 'citations',
  prefNavItems: [],
  routes: [
    {
      match: (hash) => {
        if (hash === 'citations-manage') return { initialTab: 'ledger' };
        if (hash.startsWith('citations-manage/')) {
          return { initialTab: hash.slice('citations-manage/'.length) };
        }
        return null;
      },
      permission: 'citations.manage',
      component: CitationsManageWrapper,
    },
  ],
};

export default citationsModule;

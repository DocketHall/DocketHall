/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

import BillingManagePage from '../../core/BillingManagePage.jsx';
import { useFeature } from '../../core/features.js';
import { useUrlTab } from '../../core/useUrlTab.js';
import UtilityAccountsTab from './UtilityAccountsTab.jsx';
import UtilityDelinquencyTab from './UtilityDelinquencyTab.jsx';
import { UTILITY_TABS } from './billing/constants.js';
import { useUtilityData } from './billing/useUtilityData.js';
import { useUtilityActions } from './billing/useUtilityActions.js';
import RatesForm from './billing/RatesForm.jsx';
import BatchBilling from './billing/BatchBilling.jsx';

export default function UtilityBillingWorkspace({ initialTab = '' }) {
  const data = useUtilityData();
  const lateFeesOn = useFeature('utilities', 'late_fees');
  const [section] = useUrlTab('utilities-manage', UTILITY_TABS, 'batch', initialTab);
  const vm = { ...data, ...useUtilityActions(data) };
  const { settingsError, loadSettings, savedSettings } = vm;

  return (
    <div className="single-column svc-page">
      {settingsError && (section === 'rates' || section === 'delinquency') && (
        <div className="error-msg" role="alert">
          {settingsError} <button type="button" className="btn sm" onClick={loadSettings}>Try again</button>
        </div>
      )}
      {section === 'accounts' && <UtilityAccountsTab outsideRatesMissing={Boolean(savedSettings && !savedSettings.outside_rates)} />}

      {section === 'delinquency' && <UtilityDelinquencyTab settings={savedSettings} />}

      {section === 'ledger' && (
        <BillingManagePage
          fixedBillType="utility"
          pageTitle="Statements & Ledger"
          pageSubtitle="Manage water, sewer, and trash utility statements, late fees, and GL reconciliation."
          sectionKey="utilities-manage"
          lateFeesOn={lateFeesOn}
          hideTabs
        />
      )}
      {section === 'rates' && <RatesForm vm={vm} />}

      {section === 'batch' && <BatchBilling vm={vm} />}
    </div>
  );
}

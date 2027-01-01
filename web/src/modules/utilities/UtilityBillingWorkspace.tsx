/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

import { useMemo, useState } from 'react';
import BillingManagePage from '../../core/BillingManagePage.jsx';
import { useFeature } from '../../core/features.js';
import { useTab } from '../../core/address.js';
import { useApi } from '../../core/useApi.js';
import UtilityAccountsTab from './UtilityAccountsTab.jsx';
import UtilityDelinquencyTab from './UtilityDelinquencyTab.jsx';
import { EMPTY_SETTINGS, UTILITY_TABS } from './billing/constants.js';
import { useBatchSending } from './billing/useBatchSending.js';
import RatesForm from './billing/RatesForm.jsx';
import BatchBilling from './billing/BatchBilling.jsx';
import LoadError from '../../core/LoadError.jsx';
import type { CsvBatchResult, UtilitySettings } from './types.js';
import type { UtilitySettingsOut } from '../../core/apiTypes/index.js';

export default function UtilityBillingWorkspace() {
  const loaded = useApi<UtilitySettingsOut>('/api/utilities/settings', { once: true, fallback: 'Failed to load utility settings' });
  const { data } = loaded;
  const settings = useMemo<UtilitySettings | null>(() => (data ? { ...EMPTY_SETTINGS, ...data } : null), [data]);
  const lateFeesOn = useFeature('utilities', 'late_fees');
  const [section] = useTab('utilities-manage', UTILITY_TABS);
  // What the last import made, and what is being sent, are still there after a look at another tab.
  const [imported, setImported] = useState<CsvBatchResult | null>(null);
  const sending = useBatchSending();

  return (
    <div className="single-column">
      {loaded.error && (section === 'rates' || section === 'delinquency') && (
        <LoadError message={loaded.error} onRetry={loaded.reload} />
      )}
      {section === 'accounts' && <UtilityAccountsTab outsideRatesMissing={Boolean(settings && !settings.outside_rates)} />}

      {section === 'delinquency' && <UtilityDelinquencyTab settings={settings} />}

      {section === 'ledger' && (
        <BillingManagePage
          fixedBillType="utility"
          pageTitle="Statements & Ledger"
          pageSubtitle="Manage water, sewer, and trash utility statements and late fees."
          sectionKey="utilities-manage"
          lateFeesOn={lateFeesOn}
          hideTabs
        />
      )}
      {section === 'rates' && <RatesForm saved={settings} onSaved={(now) => loaded.change(() => now)} />}

      {section === 'batch' && <BatchBilling imported={imported} onImported={setImported} sending={sending} />}
    </div>
  );
}

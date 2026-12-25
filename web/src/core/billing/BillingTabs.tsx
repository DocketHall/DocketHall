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
import type { Ledger } from '../componentTypes.js';
import { handleTabListKeyDown, tabAttrs } from '../a11y.js';

interface BillingTabsProps {
  tab: string;
  setTab: (tab: string) => void;
  fixedBillType: string;
  ledger: Ledger;
  lateFeesOn: boolean;
  billCount: number;
  hasMore: boolean;
}

export default function BillingTabs({ tab, setTab, fixedBillType, ledger, lateFeesOn, billCount, hasMore }: BillingTabsProps) {
  return (
    <div className="tabs" role="tablist" aria-label="Billing sections" onKeyDown={handleTabListKeyDown}>
      <button role="tab" aria-selected={tab === 'ledger'} {...tabAttrs('billing', 'ledger', tab)} tabIndex={tab === 'ledger' ? 0 : -1} type="button" className={`btn sm${tab === 'ledger' ? ' active' : ''}`} onClick={() => setTab('ledger')}>
        Bills &amp; Ledger ({billCount}{hasMore ? '+' : ''})
      </button>
      {fixedBillType !== 'utility' && (
        <button role="tab" aria-selected={tab === 'create'} {...tabAttrs('billing', 'create', tab)} tabIndex={tab === 'create' ? 0 : -1} type="button" className={`btn sm${tab === 'create' ? ' active' : ''}`} onClick={() => setTab('create')}>
          {ledger.create}
        </button>
      )}
      {lateFeesOn && (
        <button role="tab" aria-selected={tab === 'tools'} {...tabAttrs('billing', 'tools', tab)} tabIndex={tab === 'tools' ? 0 : -1} type="button" className={`btn sm${tab === 'tools' ? ' active' : ''}`} onClick={() => setTab('tools')}>
          {fixedBillType === 'utility' ? 'Late Fees' : 'CSV Import & Late Fees'}
        </button>
      )}
      <button role="tab" aria-selected={tab === 'reconciliation'} {...tabAttrs('billing', 'reconciliation', tab)} tabIndex={tab === 'reconciliation' ? 0 : -1} type="button" className={`btn sm${tab === 'reconciliation' ? ' active' : ''}`} onClick={() => setTab('reconciliation')}>
        GL &amp; Reconciliation
      </button>
    </div>
  );
}

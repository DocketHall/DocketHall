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

import React, { useMemo, useState } from 'react';
import type { BillRecord, Ledger } from './componentTypes.js';
import { tabPanelAttrs } from './a11y.js';
import Kept from './Kept.jsx';
import PaymentReversalsCard from './PaymentReversalsCard.jsx';
import UnappliedPaymentsCard from './UnappliedPaymentsCard.jsx';
import { useTab } from './address.js';
import { usePagination } from './Pagination.jsx';
import { usePageTitle } from './pageTitle.js';
import BillingTabs from './billing/BillingTabs.jsx';
import CreateBillTab from './billing/CreateBillTab.jsx';
import LedgerTab from './billing/LedgerTab.jsx';
import ReconciliationTab from './billing/ReconciliationTab.jsx';
import RecordPaymentDialog from './billing/RecordPaymentDialog.jsx';
import ToolsTab from './billing/ToolsTab.jsx';
import { LEDGERS } from './billing/constants.js';
import { useBillActions } from './billing/useBillActions.js';
import { useBills } from './billing/useBills.js';
import { useCreateBill } from './billing/useCreateBill.js';

const BILLING_TABS = ['ledger', 'create', 'tools', 'reconciliation'];

interface BillingManagePageProps {
  fixedBillType?: string;
  pageTitle?: string;
  pageSubtitle?: string;
  hideTabs?: boolean;
  sectionKey?: string;
  lateFeesOn?: boolean;
}

export default function BillingManagePage({ fixedBillType = 'utility', pageTitle = '', pageSubtitle = '', hideTabs = false, sectionKey = 'license-fees', lateFeesOn = true }: BillingManagePageProps) {
  const ledger = (LEDGERS as Record<string, Ledger>)[fixedBillType] || LEDGERS.utility;
  const allTypes = ledger.types.join(',');
  const tabs = useMemo(() => BILLING_TABS.filter((t) => t !== 'tools' || lateFeesOn), [lateFeesOn]);
  const [tab, setTab] = useTab(sectionKey, tabs);
  usePageTitle(hideTabs ? '' : ({ ledger: 'Bills & Ledger', create: 'Create Bill', tools: 'Import & Late Fees', reconciliation: 'Reconciliation' } as Record<string, string>)[tab]);
  const [filters, setFilters] = useState({ type: allTypes, status: '', q: '' });
  const bills = useBills(filters);
  const pg = usePagination(bills.items, 25);
  const [totalsFilters, setTotalsFilters] = useState({ from: '', to: '', type: allTypes, status: '' });
  const { form, payerFrom, billAgain, takeFocus } = useCreateBill({ ledger, within: `/app/${sectionKey}`, setTab });
  const [paying, setPaying] = useState<{ bill: BillRecord; mode: 'payment' | 'refund' } | null>(null);
  const { handleReopen, handleSetStatus, handleDelete } = useBillActions();

  return (
    <section id={`section-${sectionKey}`} className="shrinkable">
      <div className="gap-below">
        <h1 className="flush">{pageTitle}</h1>
        <p className="muted subtitle">
          {pageSubtitle}
        </p>
      </div>

      {!hideTabs && (
        <BillingTabs
          tab={tab}
          setTab={setTab}
          fixedBillType={fixedBillType}
          ledger={ledger}
          lateFeesOn={lateFeesOn}
          billCount={bills.items.length}
          hasMore={bills.hasMore}
        />
      )}
      <div {...(hideTabs ? {} : tabPanelAttrs('billing', tab))}>

      {tab === 'reconciliation' && <ReconciliationTab ledger={ledger} filters={totalsFilters} setFilters={setTotalsFilters} />}

      <Kept shown={tab === 'tools'}><ToolsTab fixedBillType={fixedBillType} ledger={ledger} within={`/app/${sectionKey}`} /></Kept>

      {tab === 'create' && <CreateBillTab fixedBillType={fixedBillType} ledger={ledger} draft={{ form, payerFrom, takeFocus }} />}

      {tab === 'ledger' && <UnappliedPaymentsCard />}
      {tab === 'ledger' && <PaymentReversalsCard />}
      {tab === 'ledger' && (
        <LedgerTab
          ledger={ledger}
          filters={filters}
          setFilters={setFilters}
          bills={bills}
          pg={pg}
          rowActions={{
            onRecordPayment: (bill, mode) => setPaying({ bill, mode }),
            onSetStatus: handleSetStatus,
            onReopen: handleReopen,
            onDelete: handleDelete,
            onBillAgain: fixedBillType === 'utility' ? undefined : billAgain,
          }}
        />
      )}

      {paying && <RecordPaymentDialog bill={paying.bill} mode={paying.mode} onClose={() => setPaying(null)} />}
      </div>
    </section>
  );
}

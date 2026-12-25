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

import React, { useEffect, useMemo } from 'react';
import type { Ledger } from './componentTypes.js';
import { tabPanelAttrs } from './a11y.js';
import PaymentReversalsCard from './PaymentReversalsCard.jsx';
import UnappliedPaymentsCard from './UnappliedPaymentsCard.jsx';
import { useUrlTab } from './useUrlTab.js';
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
import { useBillTools } from './billing/useBillTools.js';
import { useBills } from './billing/useBills.js';
import { useCreateBill } from './billing/useCreateBill.js';
import { useReconciliation } from './billing/useReconciliation.js';
import { useRecordPayment } from './billing/useRecordPayment.js';

const BILLING_TABS = ['ledger', 'create', 'tools', 'reconciliation'];

interface BillingManagePageProps {
  fixedBillType?: string;
  pageTitle?: string;
  pageSubtitle?: string;
  initialTab?: string;
  hideTabs?: boolean;
  sectionKey?: string;
  lateFeesOn?: boolean;
}

export default function BillingManagePage({ fixedBillType = 'utility', pageTitle = '', pageSubtitle = '', initialTab = '', hideTabs = false, sectionKey = 'license-fees', lateFeesOn = true }: BillingManagePageProps) {
  const ledger = (LEDGERS as Record<string, Ledger>)[fixedBillType] || LEDGERS.utility;
  const allTypes = ledger.types.join(',');
  const tabs = useMemo(() => BILLING_TABS.filter((t) => t !== 'tools' || lateFeesOn), [lateFeesOn]);
  const [tab, setTab] = useUrlTab(sectionKey, tabs, 'ledger', initialTab);
  usePageTitle(hideTabs ? '' : ({ ledger: 'Bills & Ledger', create: 'Create Bill', tools: 'Import & Late Fees', reconciliation: 'Reconciliation' } as Record<string, string>)[tab]);
  const ledgerState = useBills(allTypes);
  const { bills, hasMore, loadBills } = ledgerState;
  const pg = usePagination(bills, 25);
  const rec = useReconciliation(allTypes, tab);
  const { loadReconciliation } = rec;
  const draft = useCreateBill({ ledger, setTab, loadBills });
  const tools = useBillTools({ ledger, loadBills });
  const payment = useRecordPayment(loadBills);
  const { confirmDialog, handleReopen, handleSetStatus, handleDelete } = useBillActions(loadBills);

  useEffect(() => {
    const onAiAction = () => {
      loadBills();
      if (tab === 'reconciliation') loadReconciliation();
    };
    window.addEventListener('dockethall:ai-action', onAiAction);
    return () => window.removeEventListener('dockethall:ai-action', onAiAction);
  }, [loadBills, loadReconciliation, tab]);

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
          billCount={bills.length}
          hasMore={hasMore}
        />
      )}
      <div {...(hideTabs ? {} : tabPanelAttrs('billing', tab))}>

      {tab === 'reconciliation' && <ReconciliationTab ledger={ledger} rec={rec} />}

      {tab === 'tools' && <ToolsTab fixedBillType={fixedBillType} ledger={ledger} tools={tools} />}

      {tab === 'create' && <CreateBillTab fixedBillType={fixedBillType} ledger={ledger} draft={draft} />}

      {tab === 'ledger' && <UnappliedPaymentsCard onResolved={loadBills} />}
      {tab === 'ledger' && <PaymentReversalsCard />}
      {tab === 'ledger' && (
        <LedgerTab
          ledger={ledger}
          ledgerState={ledgerState}
          pg={pg}
          rowActions={{
            onRecordPayment: payment.handleRecordPayment,
            onSetStatus: handleSetStatus,
            onReopen: handleReopen,
            onDelete: handleDelete,
            onBillAgain: fixedBillType === 'utility' ? undefined : draft.billAgain,
          }}
        />
      )}

      {payment.paymentBill && <RecordPaymentDialog payment={payment} />}
      {confirmDialog}
      </div>
    </section>
  );
}

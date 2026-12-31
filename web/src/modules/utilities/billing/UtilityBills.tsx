/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

import DataTable from '../../../core/DataTable.jsx';
import LoadingSkeleton from '../../../core/LoadingSkeleton.jsx';
import { BILLS_LIMIT } from './constants.js';
import BillRow from './BillRow.jsx';
import { api } from '../../../core/api.js';
import { safeHttpUrl } from '../../../core/safeUrl.js';
import { useToast } from '../../../core/toast.jsx';
import { useStatementEmail } from './useBatchSending.js';
import type { Thrown, UtilityBill } from '../types.js';
import type { CheckoutOut } from '../../../core/apiTypes/index.js';

export default function UtilityBills({ bills, loaded, failed, csvImportOn, stripeEnabled, onRecordPayment }: {
  bills: UtilityBill[];
  loaded: boolean;
  failed: boolean;
  csvImportOn: boolean;
  stripeEnabled: boolean;
  onRecordPayment: (bill: UtilityBill) => void;
}) {
  const showToast = useToast();
  const sendEmails = useStatementEmail();

  async function payOnline(bill: UtilityBill) {
    try {
      const res = await api<CheckoutOut>('/api/payments/checkout', {
        method: 'POST',
        body: JSON.stringify({ item_type: 'bill', item_id: bill.id }),
      });
      const safeUrl = safeHttpUrl(res?.checkout_url);
      if (safeUrl) window.location.assign(safeUrl);
    } catch (err) {
      showToast((err as Thrown).message || 'Failed to start online payment', 'error');
    }
  }

  return (
    <div className="card stack">
      <h2 className="card-title">Utility Bills ({bills.length}{bills.length === BILLS_LIMIT ? '+' : ''})</h2>
      {bills.length === BILLS_LIMIT && (
        <p className="flush">Showing the newest {BILLS_LIMIT} bills. Older ones are in the Statements &amp; Ledger view.</p>
      )}
      {!loaded ? (
        !failed && <LoadingSkeleton variant="table" label="Loading bills…" />
      ) : bills.length === 0 ? (
        <p className="muted flush">No utility bills generated yet.{csvImportOn ? ' Upload a CSV above to get started.' : ''}</p>
      ) : (
        <div role="region" aria-label="Utility Bills" tabIndex={0} className="scroll-x">
          <DataTable aria-label="Utility Bills" className="data-table">
            <thead>
              <tr>
                <th scope="col">Ref #</th>
                <th scope="col">Account #</th>
                <th scope="col">Customer</th>
                <th scope="col">Service Address</th>
                <th scope="col">Due Date</th>
                <th scope="col">Amount Due</th>
                <th scope="col">Status</th>
                <th scope="col">Mail Status</th>
                <th scope="col">Actions</th>
              </tr>
            </thead>
            <tbody>
                {bills.map((b) => (
                  <BillRow key={b.id} b={b} stripeEnabled={stripeEnabled} onRecordPayment={onRecordPayment} onPayOnline={payOnline} onEmail={(bill) => sendEmails(`/api/utilities/bills/${bill.id}/email`)} />
                ))}
            </tbody>
          </DataTable>
        </div>
      )}
    </div>
  );
}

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
import type { UtilityViewModel } from './useUtilityActions.js';

export default function UtilityBills({ vm }: { vm: UtilityViewModel }) {
  const { bills, listsLoaded, listsError, csvImportOn, stripeEnabled, setPaymentBill, setPayAmount, handlePayOnline, handleEmailBill } = vm;
  return (
    <div className="card stack">
      <h2 className="card-title">Utility Bills ({bills.length}{bills.length === BILLS_LIMIT ? '+' : ''})</h2>
      {bills.length === BILLS_LIMIT && (
        <p className="flush">Showing the newest {BILLS_LIMIT} bills. Older ones are in the Statements &amp; Ledger view.</p>
      )}
      {!listsLoaded ? (
        !listsError && <LoadingSkeleton variant="table" label="Loading bills…" />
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
                  <BillRow key={b.id} b={b} stripeEnabled={stripeEnabled} setPaymentBill={setPaymentBill} setPayAmount={setPayAmount} handlePayOnline={handlePayOnline} handleEmailBill={handleEmailBill} />
                ))}
            </tbody>
          </DataTable>
        </div>
      )}
    </div>
  );
}

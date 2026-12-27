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
import DataTable from '../../core/DataTable.jsx';
import { formatDateOnly } from '../../core/api.js';
import RequestAccessibleVersionButton from '../../core/RequestAccessibleVersionButton.jsx';
import { billDocumentTitle, billPagePath, remainingCents } from '../../core/billPayments.js';
import { formatCents } from '../../core/money.js';
import BillActions from './BillActions.jsx';
import type { BillActionsShared } from './BillActions.jsx';
import type { PublicBill } from './types.js';
import { inWords } from '../../core/words.js';

function BillCells({ bill: b }: { bill: PublicBill }) {
  return (
    <>
      <td>
        <strong>{b.reference_number}</strong>
        {b.late_fee_applied && <div><span className="badge draft">Late Fee Added</span></div>}
        {b.dispute_status === 'contested' && <div><span className="badge draft">Hearing Requested</span></div>}
      </td>
      <td>{inWords('bill_type', b.bill_type)}</td>
      <td>{b.account_number || b.service_address || '—'}</td>
      <td>
        <div>{b.description || '—'}</div>
        {Array.isArray(b.line_items) && b.line_items.length > 0 && (
          <div className="muted small-text">
            {b.line_items.map((li) => `${li.label}${li.amount ? `: ${li.amount}` : ''}`).join(' · ')}
          </div>
        )}
      </td>
      <td>{formatDateOnly(b.due_date, '—')}</td>
      <td>
        <strong>{b.amount_due}</strong>
        {b.amount_paid && <div className="muted small-text">Paid: {b.amount_paid}</div>}
        {b.payment_status === 'partial' && <div><strong>Still due: {formatCents(remainingCents(b))}</strong></div>}
      </td>
      <td>
        <span className={`badge ${b.payment_status === 'paid' ? 'active' : (b.payment_status === 'waived' ? 'draft' : 'disabled')}`}>
          {inWords('bill_status', b.payment_status)}
        </span>
      </td>
    </>
  );
}

/** What a lookup found. `proofFor` gives the detail that opens a bill again. */
export default function BillResults({ results, citationsOnly = false, searched, proofFor, ...actions }: BillActionsShared & {
  results: PublicBill[];
  citationsOnly?: boolean;
  searched: { term: string; proof: string };
  proofFor: (bill: PublicBill) => string;
}) {
  if (results.length === 0 && citationsOnly) {
    return (
      <p className="muted">
        No matching citations found for "{searched.term}".{' '}
        {searched.proof
          ? 'Check that both details match your citation. With an Account #, the second detail must be the Citation #.'
          : 'Also enter a second detail from your citation.'}
      </p>
    );
  }
  if (results.length === 0) {
    return (
      <p className="muted">
        No matching utility bills, citations, or fees found for "{searched.term}".{' '}
        {searched.proof
          ? 'Check that both details match your bill. With an Account #, the second detail must be a Reference #, your street number or your last name.'
          : 'Also enter a second detail from your bill.'}
      </p>
    );
  }
  // One button for the whole list: on every row it outweighed Pay Online.
  const documents = results.map((b) => {
    const title = billDocumentTitle(b.payment_status, b.reference_number);
    return { label: title, title, url: billPagePath(b.reference_number), sourceType: '', sourceId: null };
  });
  return (
    <>
    <div role="region" aria-label="Public bills, citations, and fees" tabIndex={0} className="scroll-x">
      <DataTable>
        <caption className="sr-only">Public bills, citations, and fees</caption>
        <thead>
          <tr>
            <th scope="col">Reference #</th>
            <th scope="col">Type</th>
            <th scope="col">Account / Address</th>
            <th scope="col">Description</th>
            <th scope="col">Due Date</th>
            <th scope="col">Amount</th>
            <th scope="col">Status</th>
            <th scope="col">Action</th>
          </tr>
        </thead>
        <tbody>
          {results.map((b) => (
            <tr key={b.id}>
              <BillCells bill={b} />
              <td>
                <BillActions bill={b} verify={proofFor(b)} {...actions} />
              </td>
            </tr>
          ))}
        </tbody>
      </DataTable>
    </div>
    <RequestAccessibleVersionButton me={actions.me} documents={documents} documentTitle={documents.length === 1 ? documents[0].title : 'a bill in this list'} />
    </>
  );
}

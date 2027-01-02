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

import DataTable from '../../core/DataTable.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { formatDateOnly } from '../../core/format.js';
import type { SpendingApprovalDetailOut } from '../../core/apiTypes/index.js';
import InvoiceForm from './InvoiceForm.jsx';

export default function InvoicesCard({ approval, canChange, onDelete }: {
  approval: SpendingApprovalDetailOut;
  canChange: boolean;
  onDelete: (invoiceId: number) => void;
}) {
  return (
    <section className="card stack" aria-labelledby="spending-invoices">
      <h2 id="spending-invoices" className="card-title">Invoices</h2>
      {!approval.invoices.length ? <EmptyState>No invoices yet.</EmptyState> : (
        <div className="scroll-x" role="region" aria-label="Invoices (scrollable)" tabIndex={0}>
          <DataTable aria-label="Invoices">
            <thead>
              <tr>
                <th scope="col">Number</th>
                <th scope="col">Date</th>
                <th scope="col">Amount</th>
                <th scope="col">Note</th>
                {canChange && <th scope="col">Actions</th>}
              </tr>
            </thead>
            <tbody>
              {approval.invoices.map((invoice) => (
                <tr key={invoice.id}>
                  <td>{invoice.number}</td>
                  <td className="nowrap">{formatDateOnly(invoice.invoiced_on)}</td>
                  <td>{invoice.amount}</td>
                  <td>
                    {invoice.note}
                    {invoice.permit_number && <div>Recovered from permit {invoice.permit_number}</div>}
                    {invoice.past_reason && <div>Past the approval: {invoice.past_reason}</div>}
                  </td>
                  {canChange && (
                    <td>
                      <button type="button" className="btn sm danger" aria-label={`Delete invoice ${invoice.number}`} onClick={() => onDelete(invoice.id)}>Delete</button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </DataTable>
        </div>
      )}
      {canChange && <InvoiceForm approvalId={approval.id} />}
    </section>
  );
}

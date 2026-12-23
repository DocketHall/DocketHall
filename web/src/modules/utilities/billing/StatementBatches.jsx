/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

import DataTable from '../../../core/DataTable.jsx';
import { formatDateOnly } from '../../../core/api.js';
import { safeHttpUrl } from '../../../core/safeUrl.js';
import BusyButton from '../../../core/BusyButton.jsx';
import RowActions from '../../../core/RowActions.jsx';

export default function StatementBatches({ batches, mailingBatchId, handleMailBatch }) {
  return (
    <div className="card" style={{ padding: '1rem', display: 'grid', gap: '.5rem' }}>
      <h2 style={{ margin: 0 }}>Recent Statement Batches</h2>
      <div role="region" aria-label="Recent Statement Batches" tabIndex={0} style={{ overflowX: 'auto' }}>
        <DataTable aria-label="Recent Statement Batches" className="data-table">
          <thead>
            <tr>
              <th scope="col">Batch ID</th>
              <th scope="col">Billing Date</th>
              <th scope="col">Bills</th>
              <th scope="col">Paid</th>
              <th scope="col"><span className="sr-only">Actions</span></th>
            </tr>
          </thead>
          <tbody>
            {batches.map((b) => (
              <tr key={b.batch_id}>
                <td><strong>{b.batch_id}</strong></td>
                <td>{formatDateOnly(b.billing_date, '—')}</td>
                <td>{b.bill_count}</td>
                <td>{b.paid_count} / {b.bill_count}</td>
                <td>
                  <RowActions label={`More actions for batch ${b.batch_id}`}>
                  <BusyButton
                    type="button"
                    className="btn sm primary"
                    aria-label={`Send via Mail Service for batch ${b.batch_id}`}
                    busy={mailingBatchId === b.batch_id}
                    onClick={() => handleMailBatch(b.batch_id)}
                  >
                    {mailingBatchId === b.batch_id ? 'Mailing…' : 'Send via Mail Service'}
                  </BusyButton>
                  <a className="btn sm" aria-label={`Download All Statements PDF for batch ${b.batch_id} (opens in new tab)`} href={safeHttpUrl(b.pdf_url) || '#'} target="_blank" rel="noreferrer">
                    Download All Statements PDF
                  <span className="sr-only"> (opens in new tab)</span></a>
                </RowActions>
              </td>
              </tr>
            ))}
          </tbody>
        </DataTable>
      </div>
    </div>
  );
}

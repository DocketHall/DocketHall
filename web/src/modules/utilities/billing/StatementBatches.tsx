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
import statementParts from './statementParts.js';
import type { StatementBatch } from '../types.js';

export default function StatementBatches({ batches, mailingBatchId, handleMailBatch, emailingBatchId, handleEmailBatch }: {
  batches: StatementBatch[];
  mailingBatchId: string;
  handleMailBatch: (batchId: string) => void;
  emailingBatchId: string;
  handleEmailBatch: (batch: StatementBatch) => void;
}) {
  return (
    <div className="card stack-md">
      <h2 className="card-title">Recent Statement Batches</h2>
      <div role="region" aria-label="Recent Statement Batches" tabIndex={0} className="scroll-x">
        <DataTable aria-label="Recent Statement Batches" className="data-table">
          <thead>
            <tr>
              <th scope="col">Batch ID</th>
              <th scope="col">Billing Date</th>
              <th scope="col">Bills</th>
              <th scope="col">Paid</th>
              <th scope="col">Emails</th>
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
                <td>{b.held_count ? `${b.held_count} not sent yet` : '—'}</td>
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
                  {(b.held_count || 0) > 0 && (
                    <BusyButton
                      type="button"
                      className="btn sm primary"
                      aria-label={`Email Residents for batch ${b.batch_id}`}
                      busy={emailingBatchId === b.batch_id}
                      onClick={() => handleEmailBatch(b)}
                    >
                      {emailingBatchId === b.batch_id ? 'Emailing…' : 'Email Residents'}
                    </BusyButton>
                  )}
                  {statementParts(safeHttpUrl(b.pdf_url), b.bill_count).map(({ href, range }) => {
                    const text = range ? `Statements ${range} PDF` : 'Download All Statements PDF';
                    return (
                      <a key={href} className="btn sm" aria-label={`${text} for batch ${b.batch_id} (opens in new tab)`} href={href} target="_blank" rel="noreferrer">
                        {text}
                      </a>
                    );
                  })}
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

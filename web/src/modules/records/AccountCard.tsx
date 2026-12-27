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
import RequestAccessibleVersionButton from '../../core/RequestAccessibleVersionButton.jsx';
import { formatDateOnly } from '../../core/api.js';
import { statusBadge } from '../../core/myAccount/statusBadge.jsx';
import { responseFileTitle } from './responseFile.js';
import type { UserPayload } from '../../core/types.js';
import type { AccountRecordsRequest } from './types.js';

export default function AccountCard({ user, items: recordsRequests }: { user: UserPayload; items: AccountRecordsRequest[] }) {
  return (
    <div className="card">
      <div className="cluster-between">
        <h2>My Public Records Requests ({recordsRequests.length})</h2>
        <a className="btn sm" href="/records">Submit New Request →</a>
      </div>
      {recordsRequests.length === 0 ? (
        <p className="muted">
          {user.email
            ? `No public records requests found for ${user.email}.`
            : 'Add an email address above to see records requests matched to your email.'}
        </p>
      ) : (
        <div role="region" aria-label="My Public Records Requests" tabIndex={0} className="scroll-x">
          <DataTable aria-label="My Public Records Requests">
            <thead>
              <tr>
                <th scope="col">Request #</th>
                <th scope="col">Subject</th>
                <th scope="col">Department</th>
                <th scope="col">Status</th>
                <th scope="col">Due Date</th>
                <th scope="col">Response File</th>
              </tr>
            </thead>
            <tbody>
              {recordsRequests.map(req => (
                <tr key={req.id}>
                  <td><strong>{req.request_number}</strong></td>
                  <td>{req.subject}</td>
                  <td>{req.department}</td>
                  <td>{statusBadge('records_request_status', req.status)}</td>
                  <td>{formatDateOnly(req.due_date, '—')}</td>
                  <td>
                    {req.fulfillment_filename && (req.status === 'ready' || req.status === 'fulfilled') ? (
                      <div className="actions">
                      <a
                        className="btn sm"
                        href={`/api/records/requests/public-download/${encodeURIComponent(req.request_number)}`}
                        target="_blank"
                        rel="noreferrer"
                      >
                        Download ({req.fulfillment_filename})
                      <span className="sr-only"> (opens in new tab)</span></a>
                      <RequestAccessibleVersionButton documentTitle={responseFileTitle(req)} documentUrl="/records" me={user} />
                      </div>
                    ) : (
                      <span className="muted">—</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </DataTable>
        </div>
      )}
    </div>
  );
}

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
import SubmittedForms from './SubmittedForms.jsx';

const TOPIC_LABELS = {
  agendas: 'Meeting Agendas & Minutes',
  notices: 'Public Notices & News',
  bids: 'Bids, RFPs & Solicitations',
  jobs: 'Job Postings',
  calendar: 'City Calendar & Events',
  permits: 'Permits & Code Updates',
  records: 'Public Records',
};

export default function FormsAndAlertsCard({ user, enabled, formSubmissions, subscriptions }) {
  return (
    <div className="card">
      <h2 style={{ marginTop: 0 }}>Form Submissions &amp; Alert Subscriptions</h2>
      {enabled.has('communications') && <SubmittedForms user={user} formSubmissions={formSubmissions} />}

    <div>
      <h3>Email Alert Subscriptions ({subscriptions.length})</h3>
      {subscriptions.length === 0 ? (
        <p className="muted">
          No active email subscriptions{user.email ? ` for ${user.email}` : ''}.{' '}
          <a href="/notices">Subscribe to city alerts →</a>
        </p>
      ) : (
        <div style={{ display: 'flex', gap: '.5rem', flexWrap: 'wrap' }}>
          {subscriptions.map(sub => (
            <span key={sub.topic} className="badge published">
              {TOPIC_LABELS[sub.topic] || sub.topic}
            </span>
          ))}
        </div>
      )}
    </div>
    </div>
  );
}

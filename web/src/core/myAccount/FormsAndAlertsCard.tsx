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
import Tag from '../Tag.jsx';
import type { AccountData, AccountPart, AccountUser } from '../componentTypes.js';

export default function FormsAndAlertsCard({ user, parts, data }: { user: AccountUser; parts: AccountPart[]; data: AccountData }) {
  const subscriptions = data.subscriptions || [];
  return (
    <div className="card">
      <h2 className="flush-top">Form Submissions &amp; Alert Subscriptions</h2>
      {parts.map(({ moduleId, forms }) => forms && <forms.Card key={moduleId} user={user} items={(data[forms.list] || []) as never[] /* the module's card knows its rows */} />)}

    <div>
      <h3>Email Alert Subscriptions ({subscriptions.length})</h3>
      {subscriptions.length === 0 ? (
        <p className="muted">
          No active email subscriptions{user.email ? ` for ${user.email}` : ''}.{' '}
          <a href="/?alerts">Subscribe to city alerts →</a>
        </p>
      ) : (
        <div className="cluster">
          {subscriptions.map(sub => (
            <Tag key={sub.topic} tone="ok">
              {sub.label || sub.topic}
            </Tag>
          ))}
        </div>
      )}
    </div>
    </div>
  );
}

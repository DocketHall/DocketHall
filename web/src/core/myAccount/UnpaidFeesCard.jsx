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
import UnpaidItemRow from './UnpaidItemRow.jsx';

export default function UnpaidFeesCard({ unpaidItems, data, user, displayName, payingKey, handlePayOnline, onNavigate, setTab }) {
  return (
    <div className="card" style={{ borderLeft: '4px solid var(--cd-amber-600)', background: 'var(--cd-amber-50)' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '.5rem', marginBottom: '.5rem' }}>
        <h2 style={{ margin: 0, color: 'var(--cd-amber-800)' }}>Action Required: Unpaid Fees ({unpaidItems.length})</h2>
      </div>
      <div style={{ display: 'grid', gap: '.5rem' }}>
        {unpaidItems.map(item => (
          <UnpaidItemRow
            key={item.key}
            item={item}
            data={data}
            user={user}
            displayName={displayName}
            payingKey={payingKey}
            handlePayOnline={handlePayOnline}
            onNavigate={onNavigate}
            setTab={setTab}
          />
        ))}
      </div>
    </div>
  );
}

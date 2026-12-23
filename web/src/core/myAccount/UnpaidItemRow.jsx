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
import PayItemControl from './PayItemControl.jsx';

export default function UnpaidItemRow({ item, data, user, displayName, payingKey, handlePayOnline, onNavigate, setTab }) {
  return (
<div
  style={{
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: '.5rem',
    background: 'var(--cd-white)',
    padding: '.6rem .8rem',
    borderRadius: '6px',
    border: '1px solid var(--cd-amber-200)',
  }}
>
  <div>
    <strong>{item.label}</strong> &middot; <span className="muted">{item.detail}</span>
  </div>
      <div style={{ display: 'flex', alignItems: 'center', gap: '.6rem', flexWrap: 'wrap' }}>
        <strong>{item.fee_amount}</strong>
        <PayItemControl
          item={item}
          data={data}
          user={user}
          displayName={displayName}
          payingKey={payingKey}
          handlePayOnline={handlePayOnline}
        />
    {item.item_type === 'permit' && (
      <button
        type="button"
        className="btn sm"
        aria-label={`View ${item.label}`}
        onClick={() => onNavigate(`my-permits/${item.item_id}`)}
      >
        View Permit <span aria-hidden="true">→</span>
      </button>
    )}
    {item.item_type === 'reservation' && (
      <button
        type="button"
        className="btn sm"
        aria-label={`View ${item.label}`}
        onClick={() => setTab('reservations')}
      >
        View Reservation <span aria-hidden="true">→</span>
      </button>
    )}
    {item.item_type === 'bill' && (
      <a
        className="btn sm"
        aria-label={`View / Pay ${item.label}`}
        href={item.reference_number ? `/pay?ref=${encodeURIComponent(item.reference_number)}` : '/pay'}
      >
        View / Pay <span aria-hidden="true">→</span>
      </a>
    )}
  </div>
</div>
  );
}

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

function ViewItem({ item, onNavigate, setTab }) {
  const { label, href, to, tab } = item.view;
  const shared = { className: 'btn sm', 'aria-label': `${label === 'View / Pay' ? label : 'View'} ${item.label}` };
  const text = <>{label} <span aria-hidden="true">→</span></>;
  if (href) return <a {...shared} href={href}>{text}</a>;
  return <button type="button" {...shared} onClick={() => (to ? onNavigate(to) : setTab(tab))}>{text}</button>;
}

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
    <ViewItem item={item} onNavigate={onNavigate} setTab={setTab} />
  </div>
</div>
  );
}

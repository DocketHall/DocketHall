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
import type { ComponentProps } from 'react';
import { formatCents } from '../money.js';
import type { Navigate } from '../componentTypes.js';
import PayItemControl from './PayItemControl.jsx';

type ViewItemProps = Pick<UnpaidItemRowProps, 'item' | 'onNavigate' | 'setTab'>;

type UnpaidItemRowProps = ComponentProps<typeof PayItemControl> & {
  onNavigate: Navigate;
  setTab: (tab: string) => void;
};

function ViewItem({ item, onNavigate, setTab }: ViewItemProps) {
  const { label, href, to, tab } = item.view;
  const shared = { className: 'btn sm', 'aria-label': `${label === 'View / Pay' ? label : 'View'} ${item.label}` };
  const text = <>{label} <span aria-hidden="true">→</span></>;
  if (href) return <a {...shared} href={href}>{text}</a>;
  return <button type="button" {...shared} onClick={() => (to ? onNavigate(to) : setTab(tab!)) /* a view without `href` or `to` names a tab */}>{text}</button>;
}

export default function UnpaidItemRow({ item, data, user, displayName, payingKey, handlePayOnline, onNavigate, setTab }: UnpaidItemRowProps) {
  return (
<div
  className="cluster-between box-pad-sm panel"
>
  <div>
    <h3 className="plain-heading cor-inline">{item.label}</h3> &middot; <span className="muted">{item.detail}</span>
  </div>
      <div className="cluster-center">
        <strong>{formatCents(item.amount_cents)}</strong>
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

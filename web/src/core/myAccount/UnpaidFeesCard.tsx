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
import type { UnpaidItem } from '../componentTypes.js';
import UnpaidItemRow from './UnpaidItemRow.jsx';

type UnpaidFeesCardProps = Omit<ComponentProps<typeof UnpaidItemRow>, 'item'> & { unpaidItems: UnpaidItem[] };

export default function UnpaidFeesCard({ unpaidItems, data, user, displayName, payingKey, handlePayOnline, onNavigate, setTab }: UnpaidFeesCardProps) {
  return (
    <div className="card box-warn">
      <div className="cluster-between gap-below-sm">
        <h2 className="flush text-warn">Action Required: Unpaid Fees ({unpaidItems.length})</h2>
      </div>
      <div className="stack-md">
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

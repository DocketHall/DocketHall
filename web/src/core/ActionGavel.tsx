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

import React, { useRef, useState } from 'react';
import { isUrgent, pendingWords, useActionItems } from './actionItems.js';
import { categoryChoices } from './ActionItemsFilters.jsx';
import { rowsFor } from './filterChoices.js';
import Popover from './Popover.jsx';
import ActionGavelPanel from './ActionGavelPanel.jsx';

function GavelIcon({ active }: { active: boolean }) {
  return (
    <svg
      width="15"
      height="15"
      viewBox="0 0 24 24"
      fill="none"
      stroke={active ? 'var(--cd-red-600)' : 'currentColor'}
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="m14 13-7.5 7.5c-.83.83-2.17.83-3 0 0 0 0 0 0 0a2.12 2.12 0 0 1 0-3L11 10" />
      <path d="m16 16 6-6" />
      <path d="m8 8 6-6" />
      <path d="m9 7 8 8" />
      <path d="m21 11-8-8" />
    </svg>
  );
}

export default function ActionGavel({ me, onNavigate }: { me?: object | null; onNavigate?: (route: string) => void }) {
  const [filter, setFilter] = useState('all');
  const popoverRef = useRef<HTMLDivElement>(null);
  const { items, more, loading, reload, busyKey, resolveOne, resolveAll } = useActionItems(me, () => popoverRef.current);

  const categories = categoryChoices(items, 'All');
  const visibleItems = rowsFor(items, categories, filter);

  if (!me) return null;

  const count = items.length;
  const hasUrgent = items.some(isUrgent);
  const pending = pendingWords(count, more);
  const badge = count > 99 ? '99+' : `${count}${more ? '+' : ''}`;

  const openRoute = (route: string) => {
    if (onNavigate) {
      onNavigate(route);
    } else {
      window.location.assign(`/app${route.startsWith('#') ? route : `#${route}`}`);
    }
  };

  return (
    <Popover
      name="Pending action items"
      panelRef={popoverRef}
      onOpen={() => void reload()}
      button={{
        className: `btn sm icon-label${count > 0 ? ' danger' : ''}${hasUrgent ? ' is-urgent' : ''}`,
        'aria-label': `Action items, ${pending}`,
        title: count > 0 ? `Action items: ${pending}` : 'Action items (all caught up)',
      }}
      label={(
        <>
          <GavelIcon active={count > 0} />
          {count > 0 && <span className="strong">{badge}</span>}
        </>
      )}
    >
      {(close) => (
        <ActionGavelPanel
          items={items}
          visibleItems={visibleItems}
          categories={categories}
          filter={filter}
          onFilter={setFilter}
          loading={loading}
          busyKey={busyKey}
          onRefresh={reload}
          onOpenRoute={(route) => { close(); openRoute(route); }}
          onResolveOne={resolveOne}
          onResolveAll={() => resolveAll(visibleItems, () => setFilter('all'))}
        />
      )}
    </Popover>
  );
}

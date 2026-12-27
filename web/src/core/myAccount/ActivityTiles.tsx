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
import { counted } from '../useResultAnnouncement.js';
import type { AccountData, AccountPart, Navigate } from '../componentTypes.js';

/** The count tiles, each opening the list it counts. */
interface ActivityTilesProps {
  parts: AccountPart[];
  data: AccountData;
  onNavigate: Navigate;
  setTab: (tab: string) => void;
}

export default function ActivityTiles({ parts, data, onNavigate, setTab }: ActivityTilesProps) {
  const counts = data.counts || {};
  const forms = counts.form_submissions ?? 0;
  const alerts = counts.subscriptions ?? 0;
  const tiles: ReturnType<NonNullable<AccountPart['tiles']>> = [
    ...parts.flatMap((part) => part.tiles?.(data) || []),
    { label: 'Bills & Citations', value: counts.bills, detail: 'By account email', tab: 'bills' },
    { label: 'Forms & Alerts', value: forms + alerts, detail: `${counted(forms, 'form')} · ${counted(alerts, 'alert')}`, tab: 'forms' },
  ];
  return (
    <div
      className="cluster gap-below"
    >
      {tiles.map(({ label, value, detail, to, tab }) => (
        <button key={label} type="button" className="card flush-bottom field-sm clickable align-start" onClick={() => (to ? onNavigate(to) : setTab(tab!)) /* a tile without `to` names a tab */}>
          <div className="muted small-text">{label}</div>
          <div className="stat-value-lg">{value ?? 0}</div>
          <div className="muted small-text">{detail}</div>
        </button>
      ))}
    </div>
  );
}

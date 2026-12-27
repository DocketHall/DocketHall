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
import type { AccountData, LinkedPart, Navigate } from '../componentTypes.js';

const LISTED = new Intl.ListFormat('en', { type: 'conjunction' });

/** Buttons to the pages where people follow what they have applied for or reported. */
interface ServicesCardProps {
  parts: LinkedPart[];
  data: AccountData;
  onNavigate: Navigate;
}

export default function ServicesCard({ parts, data, onNavigate }: ServicesCardProps) {
  return (
    <div className="card cluster-between">
      <div>
        <h2 className="card-title">Applications, Reservations &amp; Services</h2>
        <p className="muted subtitle">
          Manage {LISTED.format(parts.map((part) => part.manages))} here or on their own pages.
        </p>
      </div>
      <div className="cluster">
        {parts.flatMap((part) => part.links(data)).map((link) => (
          link.href
            ? <a key={link.label} className="btn sm" href={link.href}>{link.label}</a>
            : <button key={link.to || link.label} type="button" className="btn sm" onClick={() => onNavigate(link.to!)}>{link.label}</button>
        ))}
      </div>
    </div>
  );
}

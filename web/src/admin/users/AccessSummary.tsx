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

import type { CatalogPermission, TypePermissions } from './types.js';

/** What an account of this type, with these extra permissions, can do, in the catalog's words. */
interface AccessSummaryProps {
  role: string;
  extra: string[];
  typePermissions: TypePermissions;
  catalog: CatalogPermission[];
}

export default function AccessSummary({ role, extra, typePermissions, catalog }: AccessSummaryProps) {
  const held = new Set([...(typePermissions[role] || []), ...extra]);
  if (held.has('agendas.submit') || held.has('agendas.own_boards')) held.add('agendas.view');
  if (held.has('calendar.manage')) held.add('spots.manage');
  const can = catalog.filter(p => held.has(p.key));
  if (!typePermissions[role] || can.length === 0) return null;
  return (
    <div className="small-text gap-below" aria-live="polite">
      <strong>This person will be able to:</strong>
      <ul className="indented-list">
        {can.map(p => <li key={p.key}>{p.label}</li>)}
      </ul>
    </div>
  );
}

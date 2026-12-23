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

/** What an account of this type, with these extra permissions, can do, in the catalog's words. */
export default function AccessSummary({ role, extra, typePermissions, catalog }) {
  const held = new Set([...(typePermissions[role] || []), ...extra]);
  if (held.has('agendas.submit')) held.add('agendas.view');
  const can = catalog.filter(p => held.has(p.key));
  if (!typePermissions[role] || can.length === 0) return null;
  return (
    <div style={{ fontSize: '.86rem', margin: '.5rem 0' }} aria-live="polite">
      <strong>This person will be able to:</strong>
      <ul style={{ margin: '.25rem 0 0', paddingLeft: '1.2rem' }}>
        {can.map(p => <li key={p.key}>{p.label}</li>)}
      </ul>
    </div>
  );
}

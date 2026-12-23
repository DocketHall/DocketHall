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

import React, { useMemo } from 'react';
import UserRow from './UserRow.jsx';

export default function DirectoryTab({ users, loadError, loaded, loadUsers, filters, me, rowProps }) {
  const { userSearch, setUserSearch, roleFilter, setRoleFilter } = filters;
  const filteredUsers = useMemo(() => {
    const q = userSearch.trim().toLowerCase();
    return users.filter(u => {
      if (roleFilter === '_staff_council') {
        if (!['admin', 'admin_staff', 'non_admin_staff', 'council_member'].includes(u.role)) return false;
      } else if (roleFilter && u.role !== roleFilter) {
        return false;
      }
      if (!q) return true;
      return `${u.first_name || ''} ${u.last_name || ''} ${u.username || ''} ${u.email || ''} ${u.title || ''}`.toLowerCase().includes(q);
    });
  }, [users, userSearch, roleFilter]);

  return (
    <div className="card">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '.75rem', marginBottom: '.85rem' }}>
        <h2 style={{ margin: 0 }}>Users ({filteredUsers.length} of {users.length})</h2>
        <div style={{ display: 'flex', gap: '.5rem', flexWrap: 'wrap', maxWidth: '100%', minWidth: 0, flex: '1 1 260px' }}>
          <input
            placeholder="Search name, email, or username…"
            aria-label="Search users"
            style={{ flex: '1 1 180px', minWidth: 0, maxWidth: '100%' }}
            value={userSearch}
            onChange={(e) => setUserSearch(e.target.value)}
          />
          <select
            aria-label="Filter by user type"
            style={{ maxWidth: '100%' }}
            value={roleFilter}
            onChange={(e) => setRoleFilter(e.target.value)}
          >
            <option value="">All User Types</option>
            <option value="_staff_council">Staff &amp; Council Only</option>
            <option value="admin">Admin</option>
            <option value="admin_staff">Administrative Staff</option>
            <option value="non_admin_staff">Non-Administrative Staff</option>
            <option value="council_member">Council Member</option>
            <option value="applicant">Applicant / Citizen</option>
            <option value="read_only">Read-Only</option>
          </select>
        </div>
      </div>
      <div role="region" aria-label="Users directory" tabIndex={0} style={{ overflowX: 'auto', maxWidth: '100%' }}>
      <table className="responsive-cards" aria-label="Users directory">
        <thead>
          <tr>
            <th scope="col">User</th>
            <th scope="col">Email</th>
            <th scope="col">User Type</th>
            <th scope="col">Module Grants</th>
            <th scope="col">Status</th>
            <th scope="col">Actions</th>
          </tr>
        </thead>
        <tbody>
            {loadError ? (
            <tr>
              <td colSpan={6} role="alert" className="error-msg">
                Could not load users: {loadError}{' '}
                <button type="button" className="btn sm" onClick={() => loadUsers().catch(() => {})}>Try again</button>
              </td>
            </tr>
            ) : filteredUsers.length === 0 ? (
            <tr><td colSpan={6} className="muted">{loaded ? 'No users match your search or filter.' : <span role="status">Loading…</span>}</td></tr>
            ) : filteredUsers.map(u => (
              <UserRow key={u.id} user={u} me={me} loadUsers={loadUsers} {...rowProps} />
            ))}
        </tbody>
      </table>
      </div>
    </div>
  );
}

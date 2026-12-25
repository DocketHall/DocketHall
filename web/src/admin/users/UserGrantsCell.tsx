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
import type { CatalogPermission, DirectoryUser } from './types.js';

interface UserGrantsCellProps {
  user: DirectoryUser;
  permByKey: Map<string, CatalogPermission>;
  openGrantsModal: (user: DirectoryUser) => void;
}

export default function UserGrantsCell({ user: u, permByKey, openGrantsModal }: UserGrantsCellProps) {
  const explicit = Array.isArray(u.permissions) ? u.permissions : [];
  return (
    <td data-label="Module Grants">
      {u.role === 'admin' ? (
        <span className="muted nowrap">All permissions (*)</span>
      ) : (
        <div className="cluster-center">
          {explicit.length === 0 ? (
            <span className="muted small-text nowrap">Role preset only</span>
          ) : (
            <>
              {explicit.slice(0, 2).map(key => {
                const p = permByKey.get(key);
                return (
                  <span
                    key={key}
                    className="badge tone-info"
                    title={p ? `${p.label} (${key})` : key}
                  >
                    {p ? p.label : key}
                  </span>
                );
              })}
              {explicit.length > 2 && (
                <span
                  className="badge tone-neutral nowrap"
                  title={explicit.slice(2).map(k => permByKey.get(k)?.label || k).join('\n')}
                >
                  +{explicit.length - 2} more
                </span>
              )}
            </>
          )}
          <button
            type="button"
            className="btn sm nowrap"
            aria-label={`Edit Grants for ${u.username}`}
            onClick={() => openGrantsModal(u)}
          >
            Edit Grants
          </button>
        </div>
      )}
    </td>
  );
}
